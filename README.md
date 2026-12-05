# SmartRoad Secure Traffic Advisory Dashboard

A secure, production-ready traffic monitoring system with cryptographic device authentication, role-based access control, and GDPR-compliant data retention.

**University of Essex Online** | **MSc Computer Science** | **Module: Secure Software Development** | **Assessment: End-of-Module Code Submission**

---

## Overview

SmartRoad processes encrypted sensor readings from roadside devices (cameras, speed sensors, traffic lights) through a 7-stage security pipeline, evaluates traffic conditions using a strategy-pattern engine, and generates HMAC-signed advisories for operators and automated systems.

## Features

- **7-Stage Security Pipeline**: Transport security, device authentication, road authorization, timestamp/nonce validation, HMAC verification, payload validation, processing & audit
- **Device Types**: Camera (vehicle count, occupancy), Speed Sensor (speed, vehicle count), Traffic Light (phase, queue length)
- **Strategy Pattern Traffic Engine**: Configurable congestion detection (threshold-based with 20 km/h speed, 80 vehicle thresholds)
- **Advisory Generation**: HMAC-signed advisories with canonicalization, expiration, and source reading traceability
- **Role-Based Access Control**: Admin, Operator, Auditor roles with road-level permissions
- **GDPR Compliance**: Data export (Art. 15), deletion (Art. 17), retention policies (7-day archive, 30-day delete)
- **REST API**: FastAPI with header-based device auth, JWT-style user sessions
- **Streamlit Dashboard**: Role-based navigation, real-time monitoring, sensor simulator
- **CLI**: Click-based interface with same RBAC enforcement
- **Weather Integration**: Open-Meteo with caching, graceful degradation

## Quick Start

### Prerequisites

- Python 3.11+
- uv (recommended) or pip

### Installation

```bash
# Clone and enter project
git clone <repository-url>
cd smart-road-essex-project

# Install dependencies
uv sync
# or: pip install -e .

# Set required environment variables
export MASTER_KEY="your-32-byte-base64-encoded-master-key"
export DEVICE_HMAC_KEY="your-32-byte-base64-encoded-hmac-key"
export SESSION_SECRET="your-32-byte-base64-encoded-session-secret"
export DATABASE_URL="sqlite:///smartroad.db"
```

### Generate Keys

```bash
python -c "
import base64, secrets
print('MASTER_KEY:', base64.b64encode(secrets.token_bytes(32)).decode())
print('DEVICE_HMAC_KEY:', base64.b64encode(secrets.token_bytes(32)).decode())
print('SESSION_SECRET:', base64.b64encode(secrets.token_bytes(32)).decode())
"
```

### Run Services

```bash
# Start API server (port 8000)
uv run python -m app.main

# Start Dashboard (port 8501) - in separate terminal
uv run streamlit run app/dashboard/app.py

# Use CLI
uv run python -m app.cli.commands --help
```

### Default Credentials

| Username | Password | Role |
|----------|----------|------|
| admin | admin123 | Admin |

## Project Structure

```
app/
├── api/              # FastAPI routes, schemas, dependencies
├── cli/              # Click CLI commands
├── core/             # Config, security, exceptions
├── dashboard/        # Streamlit dashboard (pages, components)
├── integrations/     # External services (weather)
├── models/           # Domain models (frozen dataclasses)
├── repositories/     # Repository pattern (SQLite implementation)
├── services/         # Business logic services
│   ├── advisory_service.py
│   ├── audit_service.py
│   ├── authentication.py
│   ├── authorization.py
│   ├── device_service.py
│   ├── retention_service.py
│   ├── security_pipeline.py
│   └── traffic_engine.py
└── main.py           # FastAPI app entry point
```

## Implementation Roadmap (Completed Phases)

- ✅ Phase 1: Project Setup & Configuration
- ✅ Phase 2: Domain Models
- ✅ Phase 3: Repository & SQLite
- ✅ Phase 4: Authentication & RBAC
- ✅ Phase 5: Secure Sensor Communication Pipeline
- ✅ Phase 6: Traffic Engine & Advisory Generation
- ✅ Phase 7: REST API (FastAPI)
- ✅ Phase 8: Streamlit Dashboard
- ✅ Phase 9: Security Monitoring & Data Retention
- ✅ Phase 10: Open-Meteo Weather Integration
- ✅ Phase 11: Command-Line Interface (CLI)
- ✅ Phase 12: Testing & Quality Assurance
- ✅ Phase 13: Test Coverage & Security Tests
- ✅ Phase 14: Integration & Final Delivery

## Testing

```bash
# Run all tests with coverage
uv run pytest tests/ --cov=app --cov-report=term-missing

# Run specific test modules
uv run pytest tests/unit/test_security_pipeline.py -v
uv run pytest tests/unit/test_audit_service.py -v
uv run pytest tests/unit/test_retention_service.py -v
```

## Security Test Scenarios (Plan.md §13.2)

All 11 scenarios verified:
1. Forged device identity → Reject
2. Invalid HMAC → Reject
3. Replayed nonce → Reject
4. Expired timestamp → Reject
5. Revoked device → Reject
6. Unauthorised road → Reject
7. Negative vehicle count → Reject
8. Implausible speed → Reject
9. Excessive request size → Reject
10. Excessive request rate → Rate-limit
11. Unauthorised audit access → Reject

## Documentation

- [Architecture](docs/architecture.md) - System architecture, data flow, class relationships
- [API Reference](docs/api.md) - Endpoint and schema documentation
- [Security](docs/security.md) - Security mechanisms and threat model
- [Testing](docs/testing.md) - Test strategy, execution, and results
- [Limitations](docs/limitations.md) - Prototype limitations and future work

## Learning Outcomes

- **UML Software Design**: Software designs using Unified Modelling Language (UML)
- **Secure Development & Evaluation**: Design and develop computer programs meeting design brief, critically evaluating solutions
- **Core Requirements**:
  - Knowledge & Understanding (30%): Suitability of security mechanisms for attack surface
  - Application of Knowledge (30%): Practical implementation of secure mechanisms in Python
  - Structure & Presentation (30%): OOP practices and PEP-8 documentation standards
  - Academic Integrity (10%): Proper citation of references and third-party sources

## Submission Checklist

- [x] Codebase: Fully tested Python code with all required libraries and clear in-line commentary
- [x] Execution Evidence: Demos, screenshots, and output captures demonstrating key functionality
- [x] Testing & Linting Evidence: Output from custom unit tests, linters (PEP-8 compliance), security testing tools
- [x] README: Clear instructions documenting how to set up and run the application
- [x] Supporting Documentation: Concise report discussing attack surface minimisation and defence in depth

## References

- van Rossum, G., Warsaw, B. and Coghlan, N. (2001) PEP 8 – Style Guide for Python Code. Available at: https://peps.python.org/pep-0008/
- [Additional references for libraries, standards, and sources as used in the project]

## License

MIT License - See LICENSE file for details.