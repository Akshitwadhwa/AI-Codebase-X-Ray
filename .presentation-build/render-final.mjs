import fs from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules';
const {PresentationFile,FileBlob}=await import(pathToFileURL(runtime+'/@oai/artifact-tool/dist/artifact_tool.mjs').href);
const dir='C:/Users/anish/AI-Codebase-X-Ray/.presentation-build/final-renders';
await fs.mkdir(dir,{recursive:true});
const p=await PresentationFile.importPptx(await FileBlob.load('C:/Users/anish/AI-Codebase-X-Ray/artifacts/AI-Codebase-X-Ray-Project-Kickoff.pptx'));
for(let i=0;i<p.slides.items.length;i++){
  const blob=await p.export({slide:p.slides.getItem(i),format:'png',scale:1});
  await fs.writeFile(dir+`/slide-${i+1}.png`,new Uint8Array(await blob.arrayBuffer()));
}
console.log('Rendered all '+p.slides.items.length+' final slides');
