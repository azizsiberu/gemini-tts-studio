export function buildSnippets(input: {
  origin: string;
  text: string;
  mode: string;
  voice: string;
  expression: string;
  style: string;
  model: string;
  format: string;
}) {
  const body: Record<string, string> = {
    text: input.text || "Tulis naskah di sini.",
    voice: input.voice,
    model: input.model,
    format: input.format,
    response: "json",
  };
  if (input.mode) body.mode = input.mode;
  if (input.style.trim()) body.style = input.style.trim();
  else if (input.expression) body.expression = input.expression;
  const json = JSON.stringify(body, null, 2);
  const curl = `curl -s ${input.origin}/api/tts \\
  -H "X-API-Key: $TTS_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d @- <<'JSON'
${json}
JSON`;
  const python = `import os, requests

response = requests.post(
    "${input.origin}/api/tts",
    headers={"X-API-Key": os.environ["TTS_API_KEY"]},
    json=${json},
)
response.raise_for_status()
open("suara.${input.format === "wav_8k_mulaw" ? "wav" : input.format}", "wb").write(response.content)`;
  const javascript = `const response = await fetch("${input.origin}/api/tts", {
  method: "POST",
  headers: {
    "X-API-Key": process.env.TTS_API_KEY,
    "Content-Type": "application/json",
  },
  body: JSON.stringify(${json}),
});
if (!response.ok) throw new Error(await response.text());
const payload = await response.json();`;
  return { curl, python, javascript };
}
