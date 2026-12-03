import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
const modulePath = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';
const { Presentation, PresentationFile } = await import(pathToFileURL(modulePath).href);
const dir = 'C:/Users/anish/AI-Codebase-X-Ray/.presentation-build';
const proto = JSON.parse(await fs.readFile(dir + '/deck.json', 'utf8'));
for (const font of proto.fonts ?? []) {
  for (const embedded of font.embeddedFonts ?? []) {
    if (embedded.data && !Array.isArray(embedded.data)) {
      embedded.data = Uint8Array.from(Object.values(embedded.data));
    }
  }
}
const presentation = Presentation.load(proto);
try {
  await (await PresentationFile.exportPptx(presentation)).save(dir + '/candidate.pptx');
  console.log('Saved candidate.pptx');
} catch (error) {
  console.error(error);
  console.error('cause:', error.cause);
  process.exitCode = 1;
}
