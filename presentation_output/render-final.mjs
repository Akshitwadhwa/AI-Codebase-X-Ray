import fs from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const out='C:/Users/anish/AI-Codebase-X-Ray/presentation_output';
const modules='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules';
const {PresentationFile,FileBlob}=await import(pathToFileURL(modules+'/@oai/artifact-tool/dist/artifact_tool.mjs').href);
const {FontLibrary}=await import(pathToFileURL(modules+'/@oai/artifact-tool/node_modules/skia-canvas/lib/index.js').href);
for(const [family,base]of [['Inter','Inter'],['Space Grotesk','SpaceGrotesk']])FontLibrary.use(family,['Regular','SemiBold','Bold'].map(s=>out+'/assets/'+base+'-'+s+'.ttf'));
const dir=out+'/build/final-renders';
await fs.mkdir(dir,{recursive:true});
const p=await PresentationFile.importPptx(await FileBlob.load(out+'/AI_Codebase_XRay_Final_Presentation.pptx'));
if(p.slides.items.length!==15)throw new Error('Expected 15 slides');
for(let i=0;i<15;i++){
 const blob=await p.export({slide:p.slides.getItem(i),format:'png',scale:1.5});
 await fs.writeFile(dir+`/slide-${i+1}.png`,new Uint8Array(await blob.arrayBuffer()));
}
console.log('Rendered all 15 final exported slides');
