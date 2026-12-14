---
name: nextjs-enterprise-ui
description: Especialista en Frontend Next.js (App Router, TypeScript strict, output export para AWS Amplify), Tailwind CSS, componentes accesibles estilo shadcn/ui, Recharts y Zod con arquitectura por features y panel técnico colapsable para jurado AWS.
---

# Skill: `nextjs-enterprise-ui`

## Cuándo usar

Activa esta skill siempre que trabajes en `frontend/` para:
- Inicializar o configurar Next.js con App Router, TypeScript `strict` y `output: 'export'`.
- Implementar `amplify.yml` para despliegue continuo en AWS Amplify Hosting.
- Construir la capa de cliente HTTP tipada con validación **Zod** en `src/lib/api/`.
- Desarrollar las features de negocio (`decision-copilot`, `what-if-simulator`, `backtest-analytics`, `decision-history`).
- Diseñar la experiencia visual orientada al dueño de panadería + el panel técnico colapsable *"Ver transparencia del modelo"*.

---

## Estándares obligatorios

1. **Configuración Static Export + TypeScript Strict:**
   - `next.config.*` debe configurar `output: 'export'` y `images: { unoptimized: true }` para compatibilidad total con AWS Amplify Static Hosting y S3/CloudFront.
   - `tsconfig.json` con `"strict": true`, `"noUncheckedIndexedAccess": true` (prohibido usar `any` salvo casos excepcionales justificados).
   - URL base del backend leída exclusivamente desde `NEXT_PUBLIC_API_BASE_URL` (sin URLs hardcodeadas de producción ni secretos).
2. **Arquitectura Orientada a Features (`src/features/`):**
   - `src/features/decision-copilot/`: Selector de producto (Top 5), fecha/contexto, tarjeta hero con cantidad óptima recomendada ($q^*$), rango de demanda (`P10`–`P90`), narrativa ejecutiva de Bedrock (resumen, 3 acciones, riesgo, advertencia) y panel colapsable **"Ver transparencia del modelo"**.
   - `src/features/what-if-simulator/`: Controles interactivos para precio unitario ($p$), costo unitario ($c$), valor de recupero ($s$) y penalización por quiebre ($b$), recalculando vía backend (`/simulate-what-if`) y mostrando impacto en razón crítica y $q^*$.
   - `src/features/backtest-analytics/`: Gráficos con **Recharts** comparando Newsvendor vs. Baseline Naive (ahorro acumulado, reducción de merma en unidades, cobertura de cuantiles) + aviso claro sobre la limitación de demanda censurada.
   - `src/features/decision-history/`: Tabla/lista paginada o filtrable de decisiones guardadas en DynamoDB con indicador de origen narrativo (`bedrock` vs. `deterministic_fallback`).
3. **Capa API Tipada + Validación Zod (`src/lib/api/`):**
   - Todo payload recibido desde API Gateway debe validarse en tiempo de ejecución con esquemas **Zod** alineados con `contracts/openapi.yaml`.
   - Manejo explícito de estados de carga (*skeletons* para cold starts de SageMaker), error (mostrando mensajes amigables en español basados en RFC 7807 sin detalles técnicos crudos) y estado vacío.
4. **Diseño Centrado en el Panadero + Transparencia para el Jurado:**
   - **Idioma de UI:** Español profesional, cálido y directo (evitar jerga académica en la vista principal; hablar de *unidades a hornear*, *merma evitada*, *riesgo de quedarse sin pan*).
   - **Alto contraste y accesibilidad:** Componentes estilo `shadcn/ui` (Radix UI + Tailwind CSS), etiquetas `aria-*`, navegación por teclado y contraste AA/AAA legible en dispositivos de mostrador o escritorio.
   - **Panel Colapsable "Ver transparencia del modelo":** Oculto por defecto para no abrumar al panadero; al expandirse muestra al jurado AWS la razón crítica ($CR = c_u / (c_u + c_o)$), valores de $c_u$, $c_o$, $s$, vector completo `P10..P90`, origen de narrativa y `correlation_id`.
5. **AWS Amplify (`amplify.yml`):**
   - Incluir `frontend/amplify.yml` (o configurado para `appRoot: frontend`) con build determinista (`npm ci`, `npm run typecheck`, `npm run build`) publicando el directorio `out`.

---

## Patrones de diseño

- **Feature-Sliced Modules:** Cada feature encapsula sus propios componentes, hooks, esquemas/adaptadores locales y tests; `src/app/` solo compone rutas y layouts finos.
- **API Client + Runtime Schema Guard:** `fetchJsonWithSchema(endpoint, zodSchema, options)` centralizado en `src/lib/api/client.ts` (cero `fetch` dispersos en componentes).
- **Zero Business Math Duplication:** El frontend **nunca** reimplementa la fórmula Newsvendor por su cuenta; muestra y grafica los valores autoritativos devueltos por el backend.

---

## Checklist de verificación

- [ ] `next.config` tiene `output: 'export'` y `npm run build` genera `out/` sin errores de SSR/rutas dinámicas no exportables.
- [ ] `npm run typecheck` (`tsc --noEmit`) y linter pasan sin errores ni uso de `any`.
- [ ] Todas las respuestas de `src/lib/api/` se validan en runtime con Zod contra el contrato OpenAPI.
- [ ] La UI está 100% en español profesional, con alto contraste y panel colapsable *"Ver transparencia del modelo"*.
- [ ] `amplify.yml` está presente y alineado con `output: 'export'` (`out/`).
