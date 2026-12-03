import {pathToFileURL} from 'node:url';
import fs from 'node:fs/promises';
import {constants} from 'node:fs';
const originalLink=fs.link;
fs.link=async(source,destination)=>{try{return await originalLink(source,destination);}catch(error){if(error.code!=='EPERM')throw error;return fs.copyFile(source,destination,constants.COPYFILE_EXCL);}};
const root='C:/Users/anish/AI-Codebase-X-Ray';
const out=root+'/presentation_output';
const skill='C:/Users/anish/.codex/plugins/cache/openai-primary-runtime/presentations/26.1130.10127/skills/presentations';
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies';
process.env.RUNTIME_NODE_MODULES=runtime+'/node/node_modules';
const {finalizePresentation}=await import(pathToFileURL(skill+'/container_tools/artifact_tool_utils.mjs').href);
console.log(JSON.stringify(await finalizePresentation({
  workspaceDir:root,
  candidatePath:out+'/build/candidate.pptx',
  finalPath:out+'/AI_Codebase_XRay_Final_Presentation.pptx',
  pythonExecutable:runtime+'/python/python.exe',
  integrityValidatorPath:skill+'/container_tools/inspect_presentation_package_integrity.py',
  layoutValidatorPath:skill+'/container_tools/inspect_presentation_layout_geometry.py',
  layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--require-native-table-slide','3','--require-native-table-slide','12','--require-native-table-slide','13'],
  explicitTotalSlideCount:15,
  requiredNativeTableOwnerSlides:[3,12,13],
  requiredNativeChartOwnerSlides:[12],
  materializeLiteralChartWorkbooks:true,
  chartSources:{'ppt/slides/charts/chart1.xml':'Recorded repository retrieval experiment: eval/semantic_search_results.md:3-17. Ten synthetic Python modules and paraphrased questions. Hash Hit@1=0.10, Hit@3=0.20; Semantic Hit@1=0.80, Hit@3=0.90; Hybrid Hit@1=0.70, Hit@3=0.90. Independent source-file retrieval rates, not answer accuracy; no fresh paid rerun.'},
  fontPolicy:{basis:'user_request',families:['Inter','Space Grotesk','Consolas'],requestQuote:'Main titles: Space Grotesk or Aptos Display. Body text: Inter or Aptos. Code snippets and technical labels: JetBrains Mono or Consolas.'},
  verifyArtifactToolImport:true,
  receiptPath:root+'/.presentation-build/final15-validation.json'
}),null,2));
