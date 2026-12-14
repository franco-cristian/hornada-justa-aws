---
name: qa-security-release
description: Especialista en auditoría de seguridad y calidad pre-release (release/v1.0.0): escaneo de secretos, suites pytest/mypy/ruff y typecheck/build de Next.js, smoke tests HTTP reales contra AWS us-east-2, diagrama Mermaid + guía de íconos AWS para README y guion cronometrado de demo 4:25 min.
---

# Skill: `qa-security-release`

## Cuándo usar

Activa esta skill al cerrar cada etapa importante y obligatoriamente antes de crear o fusionar `release/v1.0.0` hacia `main` para:
- Auditar que no existan secretos, credenciales ni binarios pesados en el repositorio o historial de commits.
- Ejecutar la batería completa de pruebas y checks estáticos de ML, Backend y Frontend.
- Ejecutar *smoke tests* HTTP reales contra los endpoints desplegados en AWS `us-east-2`.
- Generar/actualizar el diagrama de arquitectura en **Mermaid** y la guía de íconos oficiales de AWS para el `README.md`.
- Redactar o validar el guion cronometrado del video demo de **4:25 minutos** (respetando el límite eliminatorio de 5:00).

---

## Estándares obligatorios

1. **Auditoría de Seguridad y Higiene Git:**
   - Verificar que no existan claves AWS (`AKIA...`), tokens, `.env` reales ni archivos prohibidos (`*.csv`, `*.tar.gz`, `node_modules/`, `.venv/`, `.next/`, `out/`, `.aws-sam/`) rastreados por Git.
   - Revisar `infra/template.yaml` confirmando región única `us-east-2`, ausencia de `Resource: "*"` injustificados y presencia de fallback en Bedrock.
2. **Puertas de Calidad de Código (Quality Gates):**
   - **ML & Backend:** `pytest` (100% pass, incluyendo invariantes Newsvendor, guardrails Bedrock y tests de *data leakage*), `mypy` y `ruff` sin errores.
   - **Frontend:** `npm run typecheck` (`tsc --noEmit`), lint y `npm run build` (`output: 'export'`) exitosos.
3. **Smoke Tests HTTP Reales contra AWS (`us-east-2`):**
   - Validar contra la `ApiBaseUrl` real de CloudFormation/SAM:
     - `GET /health` (o endpoint de estado) $\rightarrow$ `200 OK`.
     - `POST /decisions` (flujo completo: API Gateway $\rightarrow$ Lambda $\rightarrow$ SageMaker Serverless $\rightarrow$ `NewsvendorOptimizer` $\rightarrow$ Bedrock Converse $\rightarrow$ DynamoDB) $\rightarrow$ `200 OK` con esquema válido y `correlation_id`.
     - `POST /simulate-what-if` $\rightarrow$ `200 OK` con variación coherente de $q^*$.
     - `GET /backtest-report` $\rightarrow$ `200 OK` desde S3.
     - `GET /decisions` (historial) $\rightarrow$ `200 OK` desde DynamoDB.
     - Prueba negativa (`400`/`422` RFC 7807 ante payload inválido, sin stack trace).
4. **Documentación Visual de Arquitectura (`README.md` y `docs/`):**
   - Incluir diagrama **Mermaid** fiel al despliegue real en `us-east-2` (Amplify $\rightarrow$ API Gateway HTTP API $\rightarrow$ Lambdas Hexagonales $\rightarrow$ SageMaker Serverless + Bedrock Converse + DynamoDB + S3).
   - Proveer guía clara de equivalencias con **íconos oficiales AWS Architecture Icons** para diagramas de presentación.
5. **Guion Cronometrado de Video Demo (4:25 min / límite 5:00):**
   - Estructurado por bloques con marcas de tiempo exactas (ej. `0:00–0:40` Problema de merma vs. quiebre en panaderías; `0:40–1:30` Principio "SageMaker predice, Python calcula, Bedrock explica, Humano decide"; `1:30–2:55` Demo en vivo en Amplify: decisión del día, simulador What-If, panel transparencia del modelo y backtest; `2:55–3:50` Arquitectura AWS en `us-east-2` y guardrails; `3:50–4:25` Impacto económico y cierre).
   - Dejar un margen de seguridad de **35 segundos** respecto al límite eliminatorio de 5:00 minutos.

---

## Patrones de diseño

- **Release Checklist Gate:** Ningún release se aprueba con pruebas omitidas, resultados simulados reportados como reales o smoke tests sin ejecutar.
- **Evidence-First Reporting:** Todo resultado de QA debe citar exactamente el comando ejecutado, el código de salida y la evidencia observada.

---

## Checklist de verificación

- [ ] Escaneo de secretos y archivos prohibidos en Git limpio (0 hallazgos).
- [ ] `pytest`, `mypy`, `ruff`, `npm run typecheck` y `npm run build` ejecutados y aprobados tras el último cambio.
- [ ] Smoke tests HTTP contra la URL real de AWS `us-east-2` verificados end-to-end (incluyendo caso negativo RFC 7807).
- [ ] Diagrama Mermaid y guía de íconos AWS actualizados y consistentes con `infra/template.yaml`.
- [ ] Guion de video demo validado en **4:25 minutos** ($\le 5:00$ límite eliminatorio).
- [ ] Procedimiento de *teardown* documentado y listo para ejecutarse al finalizar la evaluación.
