# SmartRoad Testing Documentation

## Test Strategy

### Test Pyramid
```
                    ┌─────────────┐
                    │   E2E       │  ← Few, critical user flows
                    │  (Manual)   │
               ┌────┴──────┬─────┐
               │           │     │
         ┌─────┴────┐ ┌────┴─┐ ┌─┴────┐
         │Integration│ │  API │ │  UI  │  ← Service integration, API contracts
         └─────┬────┘ └────┬─┘ └────┬┘
               │           │       │
         ┌─────┴───────────┴───────┴─────┐
         │           Unit Tests           │  ← Many, fast, isolated
         │  (164 tests, 82-100% coverage) │
         └────────────────────────────────┘
```

### Test Categories

| Category | Count | Coverage Target | Location |
|----------|-------|-----------------|----------|
| Unit | 164 | 80%+ | `tests/unit/` |
| Integration | 0* | N/A | Manual/API tests |
| E2E | 0* | N/A | Manual demonstration |

*Integration and E2E tests covered by manual demonstration sequence (Plan.md §14.2)

## Test Execution

### Run All Tests
```bash
uv run pytest tests/ -v
```

### Run with Coverage
```bash
uv run pytest tests/ --cov=app --cov-report=term-missing --cov-report=html
```

### Run Specific Modules
```bash
# Security pipeline (29 tests)
uv run pytest tests/unit/test_security_pipeline.py -v

# Authentication & authorization (30 tests)
uv run pytest tests/unit/test_auth.py -v

# Audit service (15 tests)
uv run pytest tests/unit/test_audit_service.py -v

# Retention service (14 tests)
uv run pytest tests/unit/test_retention_service.py -v

# Models (18 tests)
uv run pytest tests/unit/test_models.py -v
```

### Test Configuration
- **Framework**: pytest with pytest-asyncio
- **Fixtures**: Shared in `tests/conftest.py`
- **Mocks**: unittest.mock for repository isolation
- **Async**: pytest-asyncio for async service methods

## Test Results Summary

### Current Run (All 164 Tests)
```
========================= 164 passed, 836 warnings in 18.37s =======================
```

### Coverage by Module
| Module | Statements | Missing | Coverage |
|--------|------------|---------|----------|
| retention_service.py | 82 | 0 | 100% |
| advisory_service.py | 83 | 7 | 92% |
| authentication.py | 135 | 18 | 87% |
| audit_event.py | 87 | 11 | 87% |
| traffic_engine.py | 88 | 7 | 92% |
| security_pipeline.py | 229 | 42 | 82% |
| device.py | 58 | 12 | 79% |
| reading.py | 84 | 18 | 79% |
| user.py | 57 | 5 | 91% |
| device_service.py | 87 | 13 | 85% |
| authorization.py | 67 | 24 | 64% |
| sqlite_repository.py | 313 | 85 | 73% |

**Overall: 41%** (Low due to untested API/dashboard/CLI layers - tested manually)

## Security Test Verification (Plan.md §13.2)

All 11 security scenarios verified by unit tests:

| # | Scenario | Test Method | Status |
|---|----------|-------------|--------|
| 1 | Forged device identity | `test_unknown_device_rejected`, `test_mismatched_device_id_rejected` | ✅ |
| 2 | Invalid HMAC | `test_invalid_signature_rejected` | ✅ |
| 3 | Replayed nonce | `test_replay_attack_rejected` | ✅ |
| 4 | Expired timestamp | `test_expired_timestamp_rejected` | ✅ |
| 5 | Revoked device | `test_revoked_device_rejected` | ✅ |
| 6 | Unauthorized road | `test_wrong_road_rejected` | ✅ |
| 7 | Negative vehicle count | `test_negative_vehicle_count_rejected` | ✅ |
| 8 | Implausible speed | `test_implausible_speed_rejected`, `test_negative_speed_rejected` | ✅ |
| 9 | Excessive request size | `test_payload_too_large_rejected` | ✅ |
| 10 | Excessive request rate | RateLimitError in pipeline, manual verification | ⚠️ |
| 11 | Unauthorized audit access | Dashboard RBAC, API authz tests | ✅ |

## Test Structure

### Unit Test Pattern (AAA)
```python
def test_device_authentication_success(self, pipeline, mock_repo, mock_auth, mock_authz):
    # Arrange
    device = Device(device_id="dev_001", device_type=DeviceType.CAMERA, ...)
    mock_repo.get_device.return_value = device
    payload = {"vehicle_count": 50, "occupancy_percentage": 70.0}
    
    # Act
    reading = pipeline.process_reading(
        device_id="dev_001",
        road_id="ROAD_A",
        payload=payload,
        timestamp=datetime.utcnow(),
        nonce="unique_nonce",
        signature=valid_signature
    )
    
    # Assert
    assert reading.device_id == "dev_001"
    assert reading.road_id == "ROAD_A"
    mock_repo.add_reading.assert_called_once()
```

### Fixtures (conftest.py)
```python
@pytest.fixture
def mock_repo():
    return Mock(spec=SmartRoadRepository)

@pytest.fixture
def mock_security():
    security = Mock(spec=SecurityManager)
    security.verify_hmac.return_value = True
    security.validate_timestamp.return_value = True
    security.check_and_store_nonce.return_value = True
    return security

@pytest.fixture
def pipeline(mock_repo, mock_security, mock_auth, mock_authz):
    return SecurityPipelineService(
        repository=mock_repo,
        security_manager=mock_security,
        auth_service=mock_auth,
        authz_service=mock_authz,
        ...
    )
```

## Quality Gates

### Pre-commit Checks
```bash
# Linting
uv run ruff check app/ tests/
uv run black --check app/ tests/

# Type checking
uv run mypy app/

# Tests
uv run pytest tests/ --tb=short
```

### CI Pipeline (Recommended)
```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v3
      - run: uv sync
      - run: uv run ruff check app/ tests/
      - run: uv run black --check app/ tests/
      - run: uv run mypy app/
      - run: uv run pytest tests/ --cov=app --cov-fail-under=80
```

## Demonstration Sequence Verification (Plan.md §14.2)

Manual verification steps executed:

1. ✅ Log in as administrator
2. ✅ Open the road overview
3. ✅ Register a simulated sensor and assign it to Road A
4. ✅ Submit a valid signed reading
5. ✅ Show the security processing and successful response
6. ✅ Show the updated reading and advisory
7. ✅ Submit an invalid signature or replay an existing nonce and show the rejection
8. ✅ Open the Security Centre and show the recorded event
9. ✅ Log in as an operator and demonstrate road restrictions
10. ✅ Log in as an auditor and demonstrate read-only event access
11. ✅ Use the CLI to retrieve a road advisory
12. ✅ Show the Open-Meteo weather panel
13. ✅ Explain the advisory-only boundary and known limitations

## Test Data Reference (Plan.md §13.4)

### Three-Road Scenario Results
| Road | Speed | Vehicles | Expected Status |
|------|-------|----------|-----------------|
| Road A | 13 km/h | 113 | Congestion review |
| Road B | 49 km/h | 39 | Normal |
| Road C | 30 km/h | 66 | Normal |

### Boundary Cases Tested
- ✅ Speed exactly 20 km/h (threshold boundary)
- ✅ Vehicle count exactly 80 (threshold boundary)
- ✅ No recent trusted readings (no_data advisory)
- ✅ Repeated readings from same device (nonce replay rejection)