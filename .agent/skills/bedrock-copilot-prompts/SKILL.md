---
name: bedrock-copilot-prompts
description: Especialista en Amazon Bedrock Converse API en us-east-2 (GLM 4.7 Flash / DeepSeek V3.2), diseño de prompts con salida JSON estructurada para panadería, guardrails de fidelidad numérica post-respuesta y fallback determinista.
---

# Skill: `bedrock-copilot-prompts`

## Cuándo usar

Activa esta skill siempre que trabajes en:
- `backend/src/infrastructure/bedrock/` (o adaptadores de narración generativa).
- Diseño, versionado o ajuste de *system prompts* y *user prompts* para el copiloto de Hornada Justa.
- Validadores de respuesta JSON del LLM, guardrails numéricos o lógica de *Circuit Breaker* y *Fallback*.

---

## Estándares obligatorios

1. **Amazon Bedrock Converse API en `us-east-2`:**
   - Usar exclusivamente `bedrock-runtime.converse(...)` en región `us-east-2`.
   - El identificador del modelo debe leerse desde la variable de entorno **`BEDROCK_MODEL_ID`** (configurable sin reescribir código; por defecto el modelo validado en `us-east-2`, ej. GLM 4.7 Flash o DeepSeek V3.2 según disponibilidad activa en Ohio).
   - Parámetros deterministas/baja temperatura (`temperature <= 0.2`, `maxTokens` acotado) para evitar divagaciones creativas.
2. **Guardrail Absoluto de Fidelidad Numérica:**
   - El prompt recibe **exclusivamente** las métricas ya calculadas por `NewsvendorOptimizer` (`optimal_quantity`, `critical_ratio`, `p10..p90`, `expected_waste_units`, `stockout_probability`, `estimated_savings`, `unit_price`, `unit_cost`, `salvage_value`).
   - El *system prompt* debe prohibir explícitamente inventar cifras, recalcular porcentajes, modificar la cantidad óptima recomendada o contradecir el resultado del dominio.
3. **Contrato de Salida Estructurada en JSON (Español Profesional):**
   - El modelo debe responder **únicamente** un objeto JSON válido (validado con Pydantic v2) con exactamente estas claves:
     - `executive_summary` (`str`): Resumen ejecutivo en **1 sola frase** clara para el dueño de panadería.
     - `concrete_actions` (`list[str]` de longitud exacta 3): **3 acciones concretas** y operativas para el panadero hoy (ej. ajuste de hornada, gestión de merma/recupero, monitoreo de hora pico).
     - `risk_explanation` (`str`): Explicación clara y sin jerga innecesaria del balance entre riesgo de quiebre de stock (*stockout*) vs. riesgo de merma (*overage*).
     - `operational_warning` (`str`): Advertencia operativa puntual (ej. sensibilidad a feriados, clima o limitación por demanda censurada).
4. **Validador Post-Respuesta + Fallback Determinista:**
   - Extraer y parsear el JSON de forma robusta (tolerando bloques Markdown ```` ```json ```` si el modelo los emite, pero rechazando payloads malformados).
   - Validar esquema con Pydantic v2 (exactamente 3 acciones, strings no vacíos).
   - **Verificador numérico post-respuesta:** comprobar que si el texto menciona la cantidad recomendada o cifras clave, estas coinciden con los valores autorizados del dominio (sin números alucinados contradictorios).
   - Si falla la API de Bedrock (`ClientError`, timeout, throttling), falla el parseo JSON o falla el guardrail numérico, el **Circuit Breaker / Fallback** debe devolver automáticamente una narrativa determinista construida en Python puro con los valores exactos de `OptimizationDecision`, marcando `narrative_source = "deterministic_fallback"` para total trazabilidad.

---

## Patrones de diseño

- **Prompt Template Separado del Adaptador:** Mantener los templates de prompt en módulos/constantes versionadas (`prompts.py`) fuera de la lógica de cliente Boto3.
- **Output Guardrail Pipeline:**
  1. `Converse API call` (con timeout acotado).
  2. `JSON Extractor & Pydantic Schema Validator`.
  3. `Numeric Consistency Checker` contra `OptimizationDecision`.
  4. `DeterministicFallbackNarrator` ante cualquier excepción o violación.
- **Zero PII in Prompts:** Nunca enviar datos personales de clientes ni credenciales en los mensajes enviados a Bedrock.

---

## Checklist de verificación

- [ ] Se utiliza `bedrock-runtime` `converse` en `us-east-2` leyendo `BEDROCK_MODEL_ID` desde configuración.
- [ ] El prompt prohíbe al LLM recalcular o inventar números y exige salida JSON en español profesional.
- [ ] La respuesta cumple estrictamente: 1 frase de resumen ejecutivo, 3 acciones concretas, explicación quiebre vs. merma y advertencia operativa.
- [ ] Existe validador post-respuesta (esquema + consistencia numérica) probado con unit tests (mockeando respuestas válidas, malformadas y con números alterados).
- [ ] Ante fallo de Bedrock o guardrail, se retorna el fallback determinista con status 200 y trazabilidad (`narrative_source`).
