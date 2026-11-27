export type SnippetInput = {
  text: string;
  mode: string | null;
  voice: string | null;
  expression: string | null;
  style: string;
  model: string;
  format: string;
};

function body(input: SnippetInput) {
  const payload: Record<string, unknown> = {
    text: input.text || "Selamat pagi, ini kabar terbaru hari ini.",
    format: input.format,
    response: "json",
    model: input.model,
  };
  if (input.mode) payload.mode = input.mode;
  if (input.voice) payload.voice = input.voice;
  if (input.style.trim()) payload.style = input.style.trim();
  else if (input.expression) payload.expression = input.expression;
  return payload;
}

export function snippets(input: SnippetInput) {
  const json = JSON.stringify(body(input), null, 2);
  const curl = `curl -s https://tts.example.com/api/tts \\\n  -H "X-API-Key: $TTS_API_KEY" \\\n  -H "Content-Type: application/json" \\\n  -d '${json.replaceAll("'", "'\\''")}'`;
  const python = `import os, requests\n\npayload = ${json}\nres = requests.post(\n    "https://tts.example.com/api/tts",\n    headers={"X-API-Key": os.environ["TTS_API_KEY"]},\n    json=payload,\n    timeout=120,\n)\nres.raise_for_status()\ndata = res.json()\nopen("suara." + data["format"], "wb").write(__import__("base64").b64decode(data["audio_base64"]))`;
  const javascript = `const payload = ${json};\nconst res = await fetch("https://tts.example.com/api/tts", {\n  method: "POST",\n  headers: {\n    "Content-Type": "application/json",\n    "X-API-Key": process.env.TTS_API_KEY,\n  },\n  body: JSON.stringify(payload),\n});\nconst data = await res.json();`;
  return { curl, python, javascript };
}

export function maskKey(key: string) {
  if (!key) return "belum diisi";
  if (key.length <= 8) return key;
  return `${key.slice(0, 8)}••••`;
}
