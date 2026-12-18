"""
Unit tests for SmartRoad dashboard sidebar component.
"""

from unittest.mock import MagicMock

import pytest

from app.dashboard.components.sidebar import get_sidebar_pages, get_sidebar_sections, get_page_icon, get_sidebar_css
from app.models.user import User, UserRole, UserStatus


class TestSidebarPages:
    """Tests for sidebar page selection logic."""

    def setup_method(self):
        """Set up test fixtures."""
        # Create test users with different roles
        self.admin_user = User(
            user_id="admin_001",
            username="admin",
            password_hash="hash",
            role=UserRole.ADMIN,
            status=UserStatus.ACTIVE,
        )

        self.operator_user = User(
            user_id="op_001",
            username="operator",
            password_hash="hash",
            role=UserRole.OPERATOR,
            status=UserStatus.ACTIVE,
            assigned_roads=frozenset(["ROAD_A"]),
        )

        self.auditor_user = User(
            user_id="aud_001",
            username="auditor",
            password_hash="hash",
            role=UserRole.AUDITOR,
            status=UserStatus.ACTIVE,
        )

    def test_sidebar_includes_overview_for_all_roles(self):
        """Test that overview page is available for all user roles."""
        admin_pages = get_sidebar_pages(self.admin_user)
        operator_pages = get_sidebar_pages(self.operator_user)
        auditor_pages = get_sidebar_pages(self.auditor_user)

        assert "overview" in admin_pages
        assert "overview" in operator_pages
        assert "overview" in auditor_pages

    def test_sidebar_admin_has_all_pages(self):
        """Test that admin users see all navigation pages."""
        pages = get_sidebar_pages(self.admin_user)

        expected_pages = [
            "overview",
            "road_detail",
            "user_management",
            "security_centre",
            "devices",
            "advisories",
            "sensor_simulator",
            "weather",
        ]
        for page in expected_pages:
            assert page in pages, f"Admin should have access to {page}"

    def test_sidebar_operator_has_limited_pages(self):
        """Test that operator users see limited navigation pages."""
        pages = get_sidebar_pages(self.operator_user)

        # Should have these
        expected_pages = [
            "overview",
            "devices",
            "advisories",
            "sensor_simulator",
            "weather",
        ]
        for page in expected_pages:
            assert page in pages, f"Operator should have access to {page}"

        # Should NOT have these
        forbidden_pages = ["road_detail", "user_management", "security_centre"]
        for page in forbidden_pages:
            assert page not in pages, f"Operator should NOT have access to {page}"

    def test_sidebar_auditor_has_minimal_pages(self):
        """Test that auditor users see minimal navigation pages."""
        pages = get_sidebar_pages(self.auditor_user)

        # Should have these (same as operator for now)
        expected_pages = [
            "overview",
            "devices",
            "advisories",
            "sensor_simulator",
            "weather",
        ]
        for page in expected_pages:
            assert page in pages, f"Auditor should have access to {page}"

        # Should NOT have these
        forbidden_pages = ["road_detail", "user_management", "security_centre"]
        for page in forbidden_pages:
            assert page not in pages, f"Auditor should NOT have access to {page}"


class TestSidebarSections:
    """Tests for sidebar page grouping into sections."""

    def setup_method(self):
        """Set up test fixtures."""
        self.admin_user = User(
            user_id="admin_001",
            username="admin",
            password_hash="hash",
            role=UserRole.ADMIN,
            status=UserStatus.ACTIVE,
        )

        self.operator_user = User(
            user_id="op_001",
            username="operator",
            password_hash="hash",
            role=UserRole.OPERATOR,
            status=UserStatus.ACTIVE,
            assigned_roads=frozenset(["ROAD_A"]),
        )

    def test_sidebar_sections_for_admin(self):
        """Test that admin pages are grouped into sections."""
        sections = get_sidebar_sections(self.admin_user)

        # Should have at least these sections
        section_names = [s["name"] for s in sections]
        assert "Main" in section_names
        assert "Management" in section_names
        assert "Tools" in section_names

        # Main section should have overview
        main_section = next(s for s in sections if s["name"] == "Main")
        assert "overview" in main_section["pages"]

        # Management section should have admin pages
        mgmt_section = next(s for s in sections if s["name"] == "Management")
        assert "road_detail" in mgmt_section["pages"]
        assert "user_management" in mgmt_section["pages"]
        assert "security_centre" in mgmt_section["pages"]

        # Tools section should have tool pages
        tools_section = next(s for s in sections if s["name"] == "Tools")
        assert "devices" in tools_section["pages"]
        assert "advisories" in tools_section["pages"]
        assert "sensor_simulator" in tools_section["pages"]
        assert "weather" in tools_section["pages"]

    def test_sidebar_sections_for_operator(self):
        """Test that operator pages are grouped into sections (no Management)."""
        sections = get_sidebar_sections(self.operator_user)

        section_names = [s["name"] for s in sections]
        assert "Main" in section_names
        assert "Tools" in section_names
        # Operator should NOT have Management section
        assert "Management" not in section_names

        # Main section should have overview
        main_section = next(s for s in sections if s["name"] == "Main")
        assert "overview" in main_section["pages"]

        # Tools section should have tool pages
        tools_section = next(s for s in sections if s["name"] == "Tools")
        assert "devices" in tools_section["pages"]
        assert "advisories" in tools_section["pages"]
        assert "sensor_simulator" in tools_section["pages"]
        assert "weather" in tools_section["pages"]


class TestPageIcons:
    """Tests for page icons (professional text-based)."""

    def test_all_pages_have_icons(self):
        """Test that all known pages have associated icons."""
        all_pages = [
            "overview", "road_detail", "user_management", "security_centre",
            "devices", "advisories", "sensor_simulator", "weather"
        ]

        for page in all_pages:
            icon = get_page_icon(page)
            assert icon is not None, f"Page '{page}' should have an icon"
            assert isinstance(icon, str), f"Icon for '{page}' should be a string"
            assert len(icon) > 0, f"Icon for '{page}' should not be empty"

    def test_known_icons(self):
        """Test specific known icons (text-based, no emojis)."""
        assert get_page_icon("overview") == "OVERVIEW"
        assert get_page_icon("devices") == "DEVICES"
        assert get_page_icon("advisories") == "ADVISORIES"
        assert get_page_icon("weather") == "WEATHER"
        assert get_page_icon("sensor_simulator") == "SIMULATOR"
        assert get_page_icon("road_detail") == "ROADS"
        assert get_page_icon("user_management") == "USERS"
        assert get_page_icon("security_centre") == "SECURITY"


class TestSidebarVisibility:
    """Tests for sidebar visibility based on authentication state."""

    def test_app_initial_sidebar_state_collapsed(self):
        """Test that app.py sets initial_sidebar_state to collapsed."""
        # This test will verify the app.py configuration
        import ast
        from pathlib import Path

        app_path = Path(__file__).parent.parent.parent / "app" / "dashboard" / "app.py"
        content = app_path.read_text()

        # Parse the AST to find the set_page_config call
        tree = ast.parse(content)
        found = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if hasattr(node.func, 'attr') and node.func.attr == 'set_page_config':
                    for kw in node.keywords:
                        if kw.arg == 'initial_sidebar_state':
                            if isinstance(kw.value, ast.Constant):
                                assert kw.value.value == "collapsed", \
                                    f"Expected initial_sidebar_state='collapsed', got '{kw.value.value}'"
                                found = True
        assert found, "initial_sidebar_state not found in set_page_config"

    def test_app_hides_auto_sidebar_nav(self):
        """Test that app.py injects CSS to hide the auto-generated Streamlit sidebar navigation."""
        from pathlib import Path

        app_path = Path(__file__).parent.parent.parent / "app" / "dashboard" / "app.py"
        content = app_path.read_text()

        # Check that CSS to hide stSidebarNav is present
        assert "stSidebarNav" in content, "Should hide auto-generated sidebar nav"
        assert "display: none" in content, "Should set display: none on sidebar nav"


class TestSidebarStyling:
    """Tests for modern sidebar styling."""

    def test_sidebar_css_contains_modern_styles(self):
        """Test that sidebar CSS includes modern styling rules."""
        css = get_sidebar_css()

        # Should have CSS for user profile
        assert ".sidebar-user-profile" in css
        assert ".sidebar-user-avatar" in css
        assert ".sidebar-user-name" in css
        assert ".sidebar-user-role" in css

        # Should have CSS for navigation sections
        assert ".sidebar-section" in css
        assert ".sidebar-section-header" in css

        # Should have CSS for nav items
        assert ".sidebar-nav-item" in css
        assert ".sidebar-nav-item:hover" in css
        assert ".sidebar-nav-item.active" in css
        assert ".sidebar-nav-icon" in css
        assert ".sidebar-nav-label" in css

        # Should have CSS for divider
        assert ".sidebar-divider" in css

        # Should use CSS custom properties for theming
        assert "--sidebar-bg" in css or "background" in css

    def test_sidebar_css_has_responsive_design(self):
        """Test that sidebar CSS includes responsive adjustments."""
        css = get_sidebar_css()

        # Should have media queries or responsive units
        assert "@media" in css or "rem" in css or "clamp" in css

    def test_sidebar_css_matches_app_theme(self):
        """Test that sidebar CSS uses colors consistent with app theme."""
        css = get_sidebar_css()

        # Should use Streamlit-compatible colors
        # Primary colors used in the app (greens, blues, grays)
        assert "#28a745" in css or "#1f77b4" in css or "var(--primary" in css or "rgb(" in css


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
