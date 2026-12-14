# Regla 03 — GitFlow, Conventional Commits e Higiene del Repositorio

Esta regla regula la estrategia de ramas, mensajes de commit y control de artefactos del monorepo.

## 1. Modelo de Ramas (GitFlow Simplificado)

- `main`: Rama de producción/release estable y desplegable en cualquier momento. Solo recibe merges desde `release/*` o `hotfix/*` (nunca commits directos durante el desarrollo de features).
- `develop`: Rama de integración continua donde convergen las funcionalidades completadas y verificadas.
- `feature/0X-<slug>`: Ramas de trabajo por etapa o historia técnica (ej. `feature/01-bootstrap-governance`, `feature/02-ml-newsvendor-pipeline`, `feature/03-hexagonal-backend`, `feature/04-nextjs-copilot-ui`). Se crean desde `develop` y se integran vía merge/PR a `develop` tras pasar pruebas.
- `release/v1.0.0`: Rama de estabilización, QA de seguridad, smoke tests contra AWS `us-east-2` y preparación de documentación/demo antes de cerrar en `main`.

## 2. Conventional Commits (Inglés Técnico)

Todo commit debe ser **atómico** (un cambio lógico coherente) y seguir estrictamente el formato:

```text
<type>(<scope>): <imperative subject in technical English>
```

- **Tipos permitidos (`type`):**
  - `feat`: Nueva funcionalidad o capacidad de producto/infraestructura.
  - `fix`: Corrección de defecto en código, ML o IaC.
  - `refactor`: Reestructuración interna sin cambio de comportamiento externo.
  - `test`: Adición o mejora de pruebas unitarias, integración o smoke tests.
  - `chore`: Mantenimiento, dependencias, configuración, bootstrap, CI/CD.
  - `docs`: Documentación (`AGENTS.md`, `README.md`, diagramas, ADRs, guion).
- **Scopes sugeridos:** `repo`, `governance`, `ml`, `domain`, `backend`, `bedrock`, `infra`, `frontend`, `contracts`, `docs`, `qa`.
- **Reglas del subject:**
  - En inglés técnico, verbo en imperativo en minúscula, sin punto final, idealmente $\le 72$ caracteres.
  - Ejemplo válido: `feat(domain): implement deterministic newsvendor optimizer with salvage value`
  - Ejemplo inválido: `actualice backend y agregue cosas.`

## 3. Prohibición de Artefactos Binarios y Pesados en Git

Está **estrictamente prohibido** versionar o commitear artefactos generados, datasets pesados o dependencias locales:

- Datasets y archivos de datos masivos: `*.csv`, `*.parquet`, `*.feather`, `*.xlsx` (excepto si hubiera un fixture sintético diminuto explícitamente aprobado en `tests/fixtures/`).
- Modelos y empaquetados ML: `*.tar.gz`, `*.joblib`, `*.pkl`, `*.bin`, `*.onnx`, `model.tar.gz`.
- Dependencias y caches: `node_modules/`, `.venv/`, `venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`.
- Builds y despliegues: `.next/`, `out/`, `.aws-sam/`, `dist/`, `build/`.
- Secretos y entorno local: `.env`, `.env.*` (salvo `.env.example`), `*.pem`, `*.key`, `samconfig.toml` con valores sensibles si aplica.

Antes de cualquier `git add` o `git commit`, verificar `git status` para confirmar que ningún binario pesado ni secreto esté en staging.
