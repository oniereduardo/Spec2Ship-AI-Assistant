# Spec2Ship Project Assistant — Commercial Enterprise License

Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved.

This repository operates under a **Dual Licensing** model:

- **Community Edition (`LICENSE`):** Governed by the [PolyForm Noncommercial License 1.0.0](LICENSE), strictly limited to individual, local-first, and noncommercial use (or explicitly permitted noncommercial organizations under PolyForm Noncommercial 1.0.0).
- **Enterprise Edition (`LICENSE-COMMERCIAL.md`):** Governed by a separate **Commercial Enterprise License** executed directly with the copyright holder (`Onier Eduardo Dip Fajardo`).

---

## 1. When a Commercial Enterprise License Is Required

A valid, written **Commercial Enterprise License** issued by the copyright holder is strictly required for any of the following activities:

1. **Corporate, Commercial, or Organizational Use:** Any internal or external business use by a company, startup, agency, consultancy, sole proprietorship, or commercial team—including using Spec2Ship Project Assistant to design, orchestrate, review, test, or ship commercial software products or client deliverables.
2. **Centralized, Server, VPC, or Cloud Deployment:** Hosting or running Spec2Ship Project Assistant on shared infrastructure, internal servers, private clouds, Kubernetes/Docker clusters, or VPC environments.
3. **Multi-User & Multi-Workspace Operation:** Enabling multi-user authentication, shared team workspaces, role-based access control (RBAC), SSO/OIDC/SAML, or cross-team federation.
4. **Access to Enterprise Packages:** Copying, executing, modifying, linking, distributing, or activating `ORCH_EDITION=enterprise` or any source file located under:
   - `backend/app/enterprise/` (see also [`backend/app/enterprise/LICENSE`](backend/app/enterprise/LICENSE))
   - `frontend/src/enterprise/`
5. **Commercial Redistribution or Hosted Services:** Incorporating Spec2Ship Project Assistant (in whole or in part) into a commercial product, managed service, SaaS offering, or paid consulting platform.

## 2. Proprietary Boundary (`enterprise/` Packages)

All files inside `backend/app/enterprise/` and `frontend/src/enterprise/` are **proprietary software** and are **explicitly excluded** from the Community Edition license in `LICENSE`. Without a valid Commercial Enterprise License:

- You may inspect the source code solely for architectural evaluation or security auditing.
- You may **not** execute, deploy, distribute, sublicense, or create derivative works from `backend/app/enterprise/` or `frontend/src/enterprise/` in production or commercial workflows.
- You may **not** remove, alter, or bypass license notices, copyright headers, or edition boundary mechanisms (`ORCH_EDITION`).

## 3. What a Commercial Enterprise License Covers

Depending on the executed commercial agreement, an Enterprise Edition license may include:

- Right to deploy Spec2Ship Project Assistant across commercial teams, multiple workspaces, and centralized servers/VPCs.
- Authorized use of `ORCH_EDITION=enterprise` and all modules under `backend/app/enterprise/` and `frontend/src/enterprise/` (including Enterprise Auth/SSO, Multi-Tenant Export/Import, Retention Policies, Extensions Evaluation Gate, and future Enterprise Roadmap capabilities as released).
- Support SLAs, onboarding assistance, security questionnaires, and custom integration agreements.

For technical architecture details and the current separation between implemented Enterprise foundations and the Enterprise Roadmap, see [`docs/ENTERPRISE.md`](docs/ENTERPRISE.md).

## 4. Third-Party Components

Third-party libraries and starter skills bundled under `defaults/skills/` remain subject to their respective open-source licenses. See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## 5. Warranty Disclaimer (Absent a Separate Agreement)

Unless explicitly superseded by a signed commercial agreement between you and the copyright holder, the software is provided **"AS IS"**, without warranty of any kind, express or implied, including but not limited to the warranties of merchantability, fitness for a particular purpose, and noninfringement.

## 6. Obtaining an Enterprise License

To request a Commercial Enterprise License, team evaluation trial, or custom agreement:

- **Copyright Holder:** Onier Eduardo Dip Fajardo
- **Repository:** <https://github.com/oniereduardo/Spec2Ship-Project-Assistant>
- **Licensing Inquiries:** Open a licensing inquiry via GitHub Discussions / Issues labeled `licensing` or contact the maintainer directly through the official GitHub profile (`@oniereduardo`).
