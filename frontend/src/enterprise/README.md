> Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required. Ver [`LICENSE-COMMERCIAL.md`](../../../LICENSE-COMMERCIAL.md) y [`backend/app/enterprise/LICENSE`](../../../backend/app/enterprise/LICENSE).

# `frontend/src/enterprise/`

Carpeta aislada para vistas, modales y controles exclusivos de la edición **Enterprise** (gestión multi-workspace, SSO, RBAC, licenciamiento y analítica de equipos).

## Reglas
- Ninguna vista de `src/features/` (Community) debe importar componentes desde `src/enterprise/`.
- Los puntos de entrada condicionales se renderizan a través de `useEdition()` / `<EnterpriseOnly>` desde `src/core/edition.jsx` y `src/pages/`.
- En modo `edition === "community"`, todos los elementos multi-usuario y de licenciamiento permanecen ocultos sin afectar el tamaño del bundle principal.
