export type SnippetInput = {
  text: string;
  mode: string | null;
  voice: string | null;
  voice2?: string | null;
  multiSpeaker?: boolean;
  expression: string | null;
  style: string;
  model: string;
  format: string;
};

function body(input: SnippetInput) {
  const payload: Record<string, unknown> = {
    text:
      input.text ||
      "Pukul 07.30 WIB, pemerintah mengalokasikan Rp1,5 triliun untuk perbaikan jalur logistik, naik 12% dari kuartal lalu.",
    format: input.format,
    response: "json",
    model: input.model,
  };
  if (input.mode) payload.mode = input.mode;
  if (input.multiSpeaker && input.voice && input.voice2) {
    payload.voices = [input.voice, input.voice2];
  } else if (input.voice) {
    payload.voice = input.voice;
  }
  if (input.style.trim()) payload.style = input.style.trim();
  else if (input.expression) payload.expression = input.expression;
  return payload;
}

export function snippets(input: SnippetInput) {
  const origin =
    typeof window !== "undefined" && window.location.origin ? window.location.origin : "https://swara.example.com";
  const endpoint = `${origin}/api/tts`;
  const json = JSON.stringify(body(input), null, 2);
  const curl = `curl -s ${endpoint} \\\n  -H "X-API-Key: $SWARA_API_KEY" \\\n  -H "Content-Type: application/json" \\\n  -d '${json.replaceAll("'", "'\\''")}'`;
  const python = `import base64, os, requests\n\npayload = ${json}\nres = requests.post(\n    "${endpoint}",\n    headers={"X-API-Key": os.environ["SWARA_API_KEY"]},\n    json=payload,\n    timeout=120,\n)\nres.raise_for_status()\ndata = res.json()\nopen(f"take.{data['format']}", "wb").write(base64.b64decode(data["audio_base64"]))`;
  const javascript = `const payload = ${json};\nconst res = await fetch("${endpoint}", {\n  method: "POST",\n  headers: {\n    "Content-Type": "application/json",\n    "X-API-Key": process.env.SWARA_API_KEY,\n  },\n  body: JSON.stringify(payload),\n});\nconst data = await res.json();`;
  return { curl, python, javascript };
}

export function maskKey(key: string) {
  if (!key) return "pakai sesi akun";
  if (key.length <= 8) return key;
  return `${key.slice(0, 8)}••••`;
}
