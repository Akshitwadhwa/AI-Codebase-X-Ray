import path from 'node:path';
import {pathToFileURL} from 'node:url';
import fs from 'node:fs/promises';
import {constants} from 'node:fs';
const originalLink=fs.link;
fs.link=async(source,destination)=>{
  try{return await originalLink(source,destination);}
  catch(error){if(error.code!=='EPERM')throw error;return fs.copyFile(source,destination,constants.COPYFILE_EXCL);}
};
const skill='C:/Users/anish/.codex/plugins/cache/openai-primary-runtime/presentations/26.1130.10127/skills/presentations';
const workspaceDir='C:/Users/anish/AI-Codebase-X-Ray';
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies';
process.env.RUNTIME_NODE_MODULES=runtime+'/node/node_modules';
const referencePath='C:/Users/anish/.codex/plugins/cache/openai-curated-remote/openai-templates/0.1.1/skills/artifact-template-project-kickoff/assets/reference.pptx';
const {finalizePresentation}=await import(pathToFileURL(skill+'/container_tools/artifact_tool_utils.mjs').href);
const result=await finalizePresentation({
  workspaceDir,
  candidatePath:workspaceDir+'/.presentation-build/candidate.pptx',
  finalPath:workspaceDir+'/artifacts/AI-Codebase-X-Ray-Project-Kickoff.pptx',
  pythonExecutable:runtime+'/python/python.exe',
  integrityValidatorPath:skill+'/container_tools/inspect_presentation_package_integrity.py',
  layoutValidatorPath:skill+'/container_tools/inspect_presentation_layout_geometry.py',
  layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--require-native-table-slide','2','--require-native-table-slide','11','--require-native-table-slide','13'],
  requestedContentSlideCount:13,
  sourceTemplatePath:referencePath,
  // The retained template itself has duplicate generic placeholder identities.
  // The cover title is checked independently against source shape 4.
  requiredNativeTableOwnerSlides:[2,11,13],
  requiredNativeChartOwnerSlides:[],
  fontPolicy:{basis:'reference',families:['Inter','Inter Medium','Inter SemiBold','Helvetica Neue','Helvetica Neue Medium'],referencePath,referenceSha256:'b1b15cb0c23ad524f9832749ec31b775719bae2bdba897de9c9d8556ca00a44c'},
  verifyArtifactToolImport:true,
  receiptPath:workspaceDir+'/.presentation-build/validation.json'
});
console.log(JSON.stringify(result,null,2));
