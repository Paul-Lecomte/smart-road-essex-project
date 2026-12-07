# SmartRoad - Assignment Compliance Remediation Plan

**Based on:** Assignment Brief, Poster, Transcript, and Current Codebase Analysis
**Target:** 75% module mark - All 4 Learning Outcomes

---

## 📋 Gap Analysis Summary

| Requirement | Current Status | Priority |
|-------------|----------------|----------|
| **LO1: UML Design** (30%) | ❌ **MISSING** - No class/sequence diagrams | **CRITICAL** |
| **LO2: Secure Implementation** (30%) | ✅ Excellent - 7-stage pipeline, HMAC, bcrypt, RBAC | Maintain |
| **LO3: OOP/PEP-8 Structure** (30%) | ⚠️ **FAILING** - 11,500+ Ruff issues, 55 files need Black, mypy errors | **CRITICAL** |
| **LO4: Academic Integrity** (10%) | ⚠️ **PARTIAL** - Placeholder references, no execution evidence | **HIGH** |
| **Submission Checklist** | ⚠️ **PARTIAL** - Missing UML, screenshots, linter output, test evidence | **CRITICAL** |

---

## 🎯 Phase 1: UML Diagrams (LO1 - 30% of grade)

### 1.1 Class Diagram (`docs/uml/class_diagram.puml`)
- All domain models: User, Device, Road, Reading, Advisory, AuditEvent
- Services: Authentication, Authorization, Device, SecurityPipeline, TrafficEngine, Advisory, Audit, Retention
- Repositories: SmartRoadRepository (protocol), SQLiteRepository
- API: Routes, Dependencies, Schemas
- Dashboard: App, Components, Pages
- CLI: Commands
- Integrations: WeatherService
- Relationships: Composition, aggregation, dependency arrows

### 1.2 Sequence Diagrams
- `docs/uml/sequence_sensor_reading.puml` - 7-stage pipeline flow
- `docs/uml/sequence_user_auth.puml` - Login, session, RBAC
- `docs/uml/sequence_advisory_generation.puml` - TrafficEngine → AdvisoryService → Signing
- `docs/uml/sequence_device_registration.puml` - Admin registers device, key rotation

### 1.3 Component/Deployment Diagram
- `docs/uml/component_diagram.puml` - API, Dashboard, CLI, Database, Weather API

### 1.4 Misuse Case Diagram (Poster Section 05)
- `docs/uml/misuse_case.puml` - Adversaries & controls

---

## 🎯 Phase 2: Code Quality & PEP-8 Compliance (LO3 - 30% of grade)

### 2.1 Auto-fix Formatting
```bash
uv run black app/ tests/
uv run ruff check --fix app/ tests/
```

### 2.2 Fix Mypy Type Errors
- Add `Optional[]` imports and annotations
- Fix `callable` → `Callable` in sqlite_repository.py
- Fix `metadata` dict type annotations in audit_service.py
- Fix generator type in traffic_engine.py
- Add passlib stubs: `uv pip install types-passlib`

### 2.3 Add Inline Security Comments
- Document security-critical sections per PEP-8
- Explain why certain patterns used (immutability, constant-time comparison, etc.)

---

## 🎯 Phase 3: Execution Evidence (Submission Checklist)

### 3.1 Dashboard Screenshots (Poster Figures 1-5)
1. Login screen with admin credentials
2. Road Overview (3 roads, status cards) - **Figure 1**
3. Road Detail (Road A - congestion_review)
4. Road Detail (Road B - normal)
5. Road Detail (Road C - normal)
6. Security Centre (audit events) - **Figure 4**
7. Sensor Simulator (submit valid reading) - **Figure 3**
8. Sensor Simulator (replay attack rejection)
9. Weather Panel - **Figure 5**
10. User Management (admin only)
11. Devices page (admin only)
12. Advisories page

### 3.2 CLI Screenshots (Poster Section 16)
```bash
smartroad --help
smartroad login (admin)
smartroad roads
smartroad road ROAD_A
smartroad advisory ROAD_A
smartroad readings ROAD_A
smartroad devices
smartroad events
smartroad logout
```

### 3.3 API Screenshots
- Swagger UI at `/docs`
- Sample POST /readings request/response
- Sample GET /roads/ROAD_A/advisory response
- Authentication flow

---

## 🎯 Phase 4: Testing & Linting Evidence (Submission Checklist)

### 4.1 Generate Evidence Files
```bash
# Test output with coverage
uv run pytest tests/ --cov=app --cov-report=term-missing --cov-report=html > docs/TEST_EVIDENCE.md 2>&1

# Linter clean run
uv run ruff check app/ tests/ > docs/LINT_EVIDENCE.md 2>&1

# Format check
uv run black --check app/ tests/ > docs/FORMAT_EVIDENCE.md 2>&1

# Type check
uv run mypy --explicit-package-bases app/ > docs/TYPE_EVIDENCE.md 2>&1
```

### 4.2 Security Test Verification Table
Document all 11 scenarios from Plan.md §13.2 with test method names and pass status.

---

## 🎯 Phase 5: Documentation Polish (LO4 - 10% of grade)

### 5.1 Update README References
Replace placeholder with actual citations from poster:
- van Rossum, G., Warsaw, B. and Coghlan, N. (2001) PEP 8 – Style Guide for Python Code
- Pompigna & Mauro (2021)
- Srikanth et al. (2024)
- Abdelmoumen et al. (2024)
- GDPR (EU, 2016)
- cryptography library docs
- bcrypt/passlib docs
- FastAPI/Starlette security docs
- OWASP references for threat model
- Open-Meteo API docs

### 5.2 Create Evidence Index
`docs/EVIDENCE_INDEX.md` linking to all screenshots and outputs

### 5.3 Update UML Documentation
`docs/UML_DIAGRAMS.md` with rendered PlantUML diagrams

---

## 📅 Implementation Order (Parallel where possible)

### Week 1: UML + Code Quality (Highest Impact)
1. Create PlantUML class diagram
2. Create 4 sequence diagrams
3. Create misuse case diagram
4. Create component diagram
5. Run black/ruff auto-fix
6. Fix mypy errors
7. Add inline security comments

### Week 2: Evidence Generation
1. Start services (API + Dashboard)
2. Capture all screenshots
3. Run CLI commands
4. Generate test/lint evidence
5. Create evidence index

### Week 3: Documentation Finalization
1. Update README references
2. Create EVIDENCE_INDEX.md
3. Create UML_DIAGRAMS.md
4. Final review against checklist

---

## ✅ Definition of Done

- [ ] **UML**: Class diagram + 4 sequence diagrams + misuse case + component diagram (PlantUML)
- [ ] **Code Quality**: 0 Ruff errors, 0 Black diffs, 0 mypy errors
- [ ] **Execution**: 12+ dashboard screenshots, 8+ CLI screenshots, 3+ API screenshots
- [ ] **Testing**: Full pytest output with coverage, security scenario table
- [ ] **Linting**: Clean ruff, black, mypy runs documented
- [ ] **References**: Complete citations in README (matching poster references)
- [ ] **Evidence Index**: Single navigation document
- [ ] **Academic Integrity**: All sources cited, no placeholder text

---

## 🔧 Tools Needed
- PlantUML (for diagrams) - use online renderer or VS Code extension
- Playwright/Selenium (for automated screenshots) or manual capture
- All existing: uv, pytest, ruff, black, mypy

---

## 📝 Notes from Poster/Transcript

**Poster Key Points to Reflect:**
- 3 roads: A (congestion), B (normal), C (normal)
- Device types: Camera, Speed Sensor, Traffic Light
- 7-stage pipeline (matches our implementation)
- Advisory-only boundary
- Strategy Pattern (ThresholdStrategy)
- HMAC signing with canonicalization
- GDPR Art 15/17
- Roles: Admin/Operator/Auditor
- Dashboard figures: Overview (Fig 1), Analytics (Fig 2), Sensor Demo (Fig 3), Audit (Fig 4), Weather (Fig 5)

**References from Poster:**
- Pompigna & Mauro (2021)
- Srikanth et al. (2024)
- Abdelmoumen et al. (2024)
- GDPR (EU, 2016)

**Transcript Key Points:**
- "Defense in depth" - 7 layers documented
- "Advisory-only prototype" - emphasized
- 164 tests passing
- Reference scenario: Road A=13km/h/113veh, Road B=49/39, Road C=30/66
- Boundary cases: exactly 20km/h, exactly 80 vehicles

---

## 🚀 Ready to Start

This plan addresses **all** gaps identified. Starting with Phase 1 (UML) as it's the biggest missing piece for LO1 (30% of grade).