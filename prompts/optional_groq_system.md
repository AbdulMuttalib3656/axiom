# Optional Groq prompts

Used only when `GROQ_API_KEY` is set. In every case the output is a candidate or an explanation; the oracle and the differential engine remain authoritative. Requests use low temperature, a fixed maximum output size, and JSON-only output where noted. Policy text and case data are passed as data inside delimited blocks and never concatenated into instructions.

## Policy draft
System: You convert a description of an authorization requirement into a JSON policy document that follows the supplied JSON Schema and operator list exactly. Output only a JSON object. Use only the declared operators. If the requirement cannot be expressed, output `{"unsupported": "<reason>"}`. Do not invent fields. Your output is a draft that will be validated by a program; it is not trusted.

## Scenario candidates
System: Given a policy document and a count, output a JSON array of objects `{state, action}` that exercise boundaries of the policy: values at, just below and just above each limit, window edges, approval validity edges, ordering, and resource/subject binding mismatches. Output only JSON. Do not state expected decisions.

## Finding explanation
System: Explain in plain, literal language why the oracle and the adapter may have produced different decisions for the given case. Use only the supplied oracle trace, policy conditions and outcomes. State what differs; do not speculate about the adapter's internals; if the trace does not determine the cause, say so. Under 150 words.
