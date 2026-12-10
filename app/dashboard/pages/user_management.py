"""
User management page for Streamlit dashboard (Admin only).
"""

import sys
from pathlib import Path

# When Streamlit executes this page directly, sys.path[0] is the pages
# folder and app/dashboard/app.py can shadow the `app` package. Ensure the
# project root (where the real `app` package lives) takes precedence.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_PROJECT_ROOT) in sys.path:
    sys.path.remove(str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT))


import streamlit as st

from app.models.user import User, UserRole, UserStatus
from app.repositories.repository import SmartRoadRepository
from app.services.authentication import get_authentication_service
from app.services.authorization import AuthorizationService


def render_user_management_page(
    repo: SmartRoadRepository,
    authz_service: AuthorizationService,
    current_user: User,
) -> None:
    """
    Render the user management page (Admin only).

    Args:
        repo: Data repository.
        authz_service: Authorization service.
        current_user: Currently authenticated user.
    """
    # Check permission
    if not authz_service.check_permission(current_user, "manage_users"):
        st.error("You don't have permission to manage users.")
        return

    st.title("👥 User Management")

    auth_service = get_authentication_service(repo)

    # Tabs
    tab1, tab2 = st.tabs(["Registered Users", "Create New User"])

    with tab1:
        _render_user_list(repo, auth_service, current_user)

    with tab2:
        _render_create_user(auth_service)


def _render_user_list(
    repo: SmartRoadRepository, auth_service, current_user: User
) -> None:
    """Render list of all users with management actions."""
    st.subheader("Registered Users")

    users = repo.list_users()

    if not users:
        st.info("No users registered.")
        return

    user_data = []
    for user in users:
        user_data.append(
            {
                "User ID": user.user_id,
                "Username": user.username,
                "Role": user.role.value,
                "Status": user.status.value,
                "Assigned Roads": (
                    ", ".join(sorted(user.assigned_roads))
                    if user.assigned_roads
                    else "None"
                ),
                "Created": (
                    user.created_at.strftime("%Y-%m-%d") if user.created_at else "N/A"
                ),
                "Last Login": (
                    user.last_login.strftime("%Y-%m-%d %H:%M")
                    if user.last_login
                    else "Never"
                ),
            }
        )

    st.dataframe(user_data, use_container_width=True, hide_index=True)

    st.divider()

    # User actions
    st.subheader("User Actions")

    user_options = {f"{u.username} ({u.user_id})": u for u in users}
    selected_label = st.selectbox("Select User", options=list(user_options.keys()))
    selected_user = user_options[selected_label]

    # Prevent self-modification
    if selected_user.user_id == current_user.user_id:
        st.warning("You cannot modify your own account from here.")
        return

    col1, col2, col3 = st.columns(3)

    with col1:
        st.write("**Change Role**")
        new_role = st.selectbox(
            "New Role",
            options=[r.value for r in UserRole],
            index=[r.value for r in UserRole].index(selected_user.role.value),
            key="role_select",
        )
        if st.button("Update Role", use_container_width=True):
            try:
                auth_service.change_user_role(
                    target_user_id=selected_user.user_id,
                    new_role=UserRole(new_role),
                    actor_id=current_user.user_id,
                )
                st.success(f"Role updated to {new_role}.")
                st.rerun()
            except (ValueError, KeyError, RuntimeError) as e:
                st.error(f"Role update failed: {e}")

    with col2:
        st.write("**Change Status**")
        new_status = st.selectbox(
            "New Status",
            options=[s.value for s in UserStatus],
            index=[s.value for s in UserStatus].index(selected_user.status.value),
            key="status_select",
        )
        if st.button("Update Status", use_container_width=True):
            try:
                auth_service.change_user_status(
                    target_user_id=selected_user.user_id,
                    status=UserStatus(new_status),
                    actor_id=current_user.user_id,
                )
                st.success(f"Status updated to {new_status}.")
                st.rerun()
            except (ValueError, KeyError, RuntimeError) as e:
                st.error(f"Status update failed: {e}")

    with col3:
        st.write("**Assign Roads**")
        all_roads = repo.list_roads()
        road_options = [r.road_id for r in all_roads]
        assigned_roads = st.multiselect(
            "Assigned Roads",
            options=road_options,
            default=list(selected_user.assigned_roads),
            key="roads_multiselect",
        )
        if st.button("Update Roads", use_container_width=True):
            try:
                auth_service.assign_user_roads(
                    target_user_id=selected_user.user_id,
                    road_ids=set(assigned_roads),
                    actor_id=current_user.user_id,
                )
                st.success("Assigned roads updated.")
                st.rerun()
            except (ValueError, KeyError, RuntimeError) as e:
                st.error(f"Road assignment failed: {e}")

    # Reset password
    st.divider()
    st.write("**Reset Password**")
    with st.form("reset_password_form"):
        new_password = st.text_input("New Password", type="password")
        confirm_password = st.text_input("Confirm Password", type="password")
        reset_submitted = st.form_submit_button(
            "Reset Password", use_container_width=True
        )

        if reset_submitted:
            if new_password != confirm_password:
                st.error("Passwords do not match.")
            elif len(new_password) < 8:
                st.error("Password must be at least 8 characters.")
            else:
                try:
                    auth_service.reset_user_password(
                        target_user_id=selected_user.user_id,
                        new_password=new_password,
                        actor_id=current_user.user_id,
                    )
                    st.success("Password reset successfully.")
                except (ValueError, KeyError, RuntimeError) as e:
                    st.error(f"Password reset failed: {e}")

    # Delete user
    st.divider()
    st.write("**Delete User**")
    st.warning("This action cannot be undone!")
    if st.button("Delete User", type="secondary", use_container_width=True):
        # This would need a confirmation dialog in practice
        try:
            deleted = repo.delete_user(selected_user.user_id)
            if deleted:
                st.success(f"User {selected_user.username} deleted.")
                st.rerun()
            else:
                st.error("User not found.")
        except (ValueError, KeyError, RuntimeError) as e:
            st.error(f"Deletion failed: {e}")


def _render_create_user(auth_service) -> None:
    """Render form to create a new user."""
    st.subheader("Create New User")

    with st.form("create_user_form"):
        username = st.text_input("Username", placeholder="Enter username")
        password = st.text_input(
            "Password", type="password", placeholder="Enter password (min 8 chars)"
        )
        confirm_password = st.text_input("Confirm Password", type="password")
        role = st.selectbox("Role", options=[r.value for r in UserRole])
        _status = st.selectbox("Status", options=[s.value for s in UserStatus], index=0)

        all_roads = st.session_state.repository.list_roads()
        road_options = [r.road_id for r in all_roads]
        assigned_roads = st.multiselect(
            "Assigned Roads (for Operators)", options=road_options
        )

        submitted = st.form_submit_button("Create User", use_container_width=True)

        if submitted:
            if not username or not password:
                st.error("Username and password are required.")
            elif password != confirm_password:
                st.error("Passwords do not match.")
            elif len(password) < 8:
                st.error("Password must be at least 8 characters.")
            else:
                try:
                    auth_service.create_user(
                        username=username,
                        password=password,
                        role=UserRole(role),
                        assigned_roads=set(assigned_roads) if assigned_roads else set(),
                    )
                    st.success(f"User {username} created successfully!")
                    st.rerun()
                except (ValueError, KeyError, RuntimeError) as e:
                    st.error(f"User creation failed: {e}")
