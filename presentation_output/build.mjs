import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const ROOT='C:/Users/anish/AI-Codebase-X-Ray';
const OUT=ROOT+'/presentation_output';
const BUILD=OUT+'/build';
const ASSETS=OUT+'/assets';
const RUNTIME='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies';
const SKILL='C:/Users/anish/.codex/plugins/cache/openai-primary-runtime/presentations/26.1130.10127/skills/presentations';
const {Presentation,PresentationFile}=await import(pathToFileURL(RUNTIME+'/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs').href);
const {FontLibrary,Canvas,loadImage}=await import(pathToFileURL(RUNTIME+'/node/node_modules/@oai/artifact-tool/node_modules/skia-canvas/lib/index.js').href);
const {defineLayoutSlot,fillLayoutSlot,addSlideNumber}=await import(pathToFileURL(SKILL+'/container_tools/native_layout_slots.mjs').href);
const {makeNativeBulletParagraphs,makeSpeakerNotesParagraphs}=await import(pathToFileURL(SKILL+'/container_tools/artifact_tool_utils.mjs').href);
await fs.mkdir(BUILD+'/renders',{recursive:true});
for(const [family,base]of [['Inter','Inter'],['Space Grotesk','SpaceGrotesk']])FontLibrary.use(family,['Regular','SemiBold','Bold'].map(s=>ASSETS+'/'+base+'-'+s+'.ttf'));
const C={bg:'#071510',panel:'#102820',green:'#10B981',lime:'#A3E635',white:'#F1F5F2',sage:'#94A89D',border:'#285B44',orange:'#FF9900'};
const F={title:'Space Grotesk',body:'Inter',code:'Consolas'};
const p=Presentation.create({slideSize:{width:1280,height:720}});
p.theme.defaultFont=F.body;
p.theme.colorScheme={name:'Developer Intelligence',themeColors:{accent1:C.green,accent2:C.lime,accent3:C.sage,accent4:C.orange,accent5:C.border,accent6:C.panel,bg1:C.bg,bg2:C.panel,tx1:C.white,tx2:C.sage,dk1:C.bg,dk2:C.panel,lt1:C.white,lt2:C.sage,hlink:C.green,folHlink:C.lime}};
let count=0;
function text(s,t,x,y,w,h,size=18,color=C.white,{bold=false,align='left',font=F.body,name='Body',valign='top'}={}){
 const sh=s.shapes.add({geometry:'textbox',name,position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 sh.text=t;sh.text.style={typeface:font,fontSize:`${size}pt`,bold,color,alignment:align,verticalAlignment:valign,insets:0,autoFit:'none',wrap:'square',lineSpacing:1.1};return sh;
}
function rect(s,x,y,w,h,fill=C.panel,border=C.border,radius=6){return s.shapes.add({geometry:radius?'roundRect':'rect',position:{left:x,top:y,width:w,height:h},fill,line:{fill:border,width:border==='none'?0:1},borderRadius:radius});}
function line(s,x1,y1,x2,y2,color=C.border,width=1){return s.shapes.add({geometry:'line',position:{left:Math.min(x1,x2),top:Math.min(y1,y2),width:Math.abs(x2-x1),height:Math.abs(y2-y1),horizontalFlip:x2<x1,verticalFlip:y2<y1},fill:'none',line:{fill:color,width}});}
function arrow(s,a,b,from='right',to='left',color=C.green){return s.shapes.connect(a,b,{kind:'elbow',fromSide:from,toSide:to,line:{fill:color,width:2},tail:{type:'triangle',width:'sm',length:'sm'}});}
function routedArrow(s,points,color=C.green){for(let i=0;i<points.length-2;i++)line(s,...points[i],...points[i+1],color,2);const [a,b]=points.slice(-2);s.shapes.add({geometry:'connector',kind:'straight',position:{left:Math.min(a[0],b[0]),top:Math.min(a[1],b[1]),width:Math.abs(b[0]-a[0]),height:Math.abs(b[1]-a[1]),horizontalFlip:b[0]<a[0],verticalFlip:b[1]<a[1]},line:{fill:color,width:2},tail:{type:'triangle',width:'sm',length:'sm'}});}
function node(s,label,x,y,w,h,{sub='',accent=C.green,size=16,fill=C.panel}={}){
 const sh=rect(s,x,y,w,h,fill,accent);const headHeight=sub?Math.min(64,h*.48):h-12;
 text(s,label,x+12,y+8,w-24,headHeight,size,C.white,{bold:true,align:'center',valign:sub?'top':'middle',font:label.endsWith('()')||label.endsWith('.py')?F.code:F.body});
 if(sub){const body=text(s,sub,x+12,y+headHeight+16,w-24,h-headHeight-22,13,C.sage,{align:'center'});body.text.style={lineSpacing:1};}return sh;
}
function footer(s,source){text(s,source,48,641,1184,27,9,C.sage,{name:'Source footnote'});}
function bullets(s,items,x,y,w,h,size=19){const sh=text(s,'',x,y,w,h,size);sh.text=makeNativeBulletParagraphs(items,{marginLeftPoints:18,hangingPoints:9,spaceAfterPoints:11});sh.text.style={typeface:F.body,fontSize:`${size}pt`,color:C.white,insets:0,autoFit:'none'};return sh;}
function heading(s,t,x,y,w,size=20,color=C.green){return text(s,t,x,y,w,40,size,color,{bold:true,name:'Panel heading'});}
const master=p.masters.add('Emerald body master');master.background.fill=C.bg;
text(master,'AI-Codebase X-Ray',48,682,500,20,10,C.sage);
addSlideNumber(master,{position:{left:1170,top:680,width:60,height:22},style:{typeface:F.code,fontSize:'10pt',color:C.sage,alignment:'right',insets:0}});
const layout=p.layouts.add('Emerald technical slide');layout.setParentLayoutId(master.id);
const titleSlot=defineLayoutSlot(layout,{name:'Title',type:'title',index:0,position:{left:48,top:34,width:1184,height:62},style:{typeface:F.title,fontSize:'34pt',bold:true,color:C.white,insets:0}});
const subSlot=defineLayoutSlot(layout,{name:'Subtitle',type:'subtitle',index:1,position:{left:48,top:104,width:1184,height:50},style:{typeface:F.body,fontSize:'18pt',color:C.sage,insets:0}});
function slide(title,subtitle=''){const s=p.slides.add({layoutId:layout.id});fillLayoutSlot(s,titleSlot,title);if(subtitle)fillLayoutSlot(s,subSlot,subtitle);count++;return s;}
async function icon(s,name,x,y,size=48){const bytes=await fs.readFile(ASSETS+'/'+name+'.png');s.images.add({blob:bytes,contentType:'image/png',alt:'Official AWS '+name+' service icon',fit:'contain',position:{left:x,top:y,width:size,height:size}});}
function table(s,values,x,y,w,h,widths,size=17){
 const t=s.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width:w,height:h,values,columnWidths:widths});
 for(let r=0;r<values.length;r++)for(let c=0;c<values[0].length;c++){
  const cell=t.getCell(r,c);cell.fill=r===0?C.border:C.panel;cell.text.style={typeface:F.body,fontSize:`${size}pt`,color:r===0?C.lime:C.white,bold:r===0,insets:10,verticalAlignment:'middle'};
 }
 t.borders.assign({fill:C.border,width:1,style:'solid'});return t;
}

// 1. Cover: all text and the dependency network remain editable.
{
 const s=p.slides.add();s.background.fill=C.bg;count++;
 text(s,'UNIVERSITY PROJECT',48,48,700,30,13,C.sage,{font:F.code});
 const coverTitle=text(s,'',48,155,720,190,62,C.white,{font:F.title,bold:true,name:'Title'});
 coverTitle.text=[{runs:[{run:'AI-Codebase',style:{color:C.white}}]},{runs:[{run:'X-Ray',style:{color:C.green}}]}];
 text(s,'AI-Powered Repository Intelligence,\nDependency Analysis and Automated Testing',48,370,725,94,21,C.white,{name:'Subtitle'});
 text(s,'BML Munjal University',48,545,880,38,22,C.white,{bold:true});
 text(s,'Department of Computer Science and Engineering',48,589,1000,32,17,C.sage);
 text(s,'Team members: [Add names]',48,645,620,26,15,C.sage);
 text(s,'Faculty mentor: [Add name]',710,645,520,26,15,C.sage);
 const nodes=[[875,180,68],[1100,205,48],[980,315,90],[1180,400,50],[840,460,58],[1045,545,60]];
 for(const [a,b]of [[0,1],[0,2],[1,2],[2,3],[2,4],[3,5],[4,5]])line(s,nodes[a][0],nodes[a][1],nodes[b][0],nodes[b][1],C.border,2);
 for(const [x,y,r]of nodes){s.shapes.add({geometry:'ellipse',position:{left:x-r/2,top:y-r/2,width:r,height:r},fill:C.panel,line:{fill:C.green,width:2}});text(s,'{ }',x-r/2,y-12,r,28,r>60?19:13,C.lime,{align:'center',font:F.code});}
}
// 2. Problem and unified response.
{
 const s=slide('Introduction and problem statement','Developers need repository context before they change code');
 text(s,'Understanding a repository\nrequires more than finding\na matching word',48,180,470,175,27,C.lime,{font:F.title,bold:true});
 rect(s,48,402,470,185);heading(s,'One workspace for evidence',70,422,420);
 text(s,'Explore structure, retrieve source, ask questions and review tests in one workspace.',70,470,420,95,19);
 const pains=['Large, unfamiliar repositories','Complex cross-file dependencies','Keyword matches miss paraphrased questions','Uncertain change impact','Manual test preparation and execution','Limited context in general-purpose AI'];
 pains.forEach((t,i)=>{text(s,String(i+1).padStart(2,'0'),570,174+i*67,44,33,15,C.green,{font:F.code});text(s,t,628,169+i*67,590,57,19);if(i<5)line(s,628,226+i*67,1228,226+i*67);});
 footer(s,'Source: repository implementation and project objectives');
}
// 3. Research comparison: concise and explicit about the engineering contribution.
{
 const s=slide('Literature review and research gap','Repository context matters across completion, retrieval and question answering');
 table(s,[['Study','Contribution','Relevance to X-Ray'],['RepoCoder\nEMNLP 2023','Iterative retrieval and generation for repository-level completion','Motivates selecting useful context from other files'],['RepoBench\nICLR 2024','Evaluates retrieval, code completion and the combined pipeline','Motivates separate retrieval and end-to-end evaluation'],['SWE-QA\nACL Findings 2026','Repository-level questions with cross-file and multi-hop reasoning','Motivates evaluating evidence-backed repository answers']],48,178,1184,365,[235,470,479],18);
 rect(s,48,567,1184,58,C.panel,C.green);text(s,'Our contribution: integrate analysis, graphs, AI assistance and testing into a usable application',67,581,1140,31,18,C.lime,{bold:true});
 footer(s,'References: Zhang et al. (2023), Liu et al. (2024), Peng et al. (2026). Full titles and links are in speaker notes.');
}
// 4. Input / processing / output.
{
 const s=slide('Proposed solution and objectives','Implemented capabilities form a unified repository intelligence workflow');
 const a=node(s,'GitHub repository',48,300,245,150,{sub:'Source files and metadata',size:20});
 const b=node(s,'AI-Codebase X-Ray',356,265,270,220,{sub:'Acquire and parse source\nBuild structured evidence\nRetrieve relevant context',size:21,accent:C.lime});arrow(s,a,b);
 const outputs=['Source-code analysis','Interactive knowledge graph','Semantic source search','Repository-aware Q&A','Dependency and impact review','Supported automated tests'];
 const outputGroup=rect(s,685,170,547,435,C.bg,C.border);heading(s,'Repository intelligence features',707,187,505,18,C.lime);
 outputs.forEach((t,i)=>node(s,t,707+(i%2)*264,242+Math.floor(i/2)*118,240,96,{size:16,accent:i===2?C.lime:C.border}));
 arrow(s,b,outputGroup,'right','left');
 footer(s,'Source: analyzer, graph, retrieval, Q&A and test-job services. Capabilities have different language and execution limits.');
}
// 5. Stack: official AWS icons appear in the deployment slide.
{
 const s=slide('Technology stack','Each layer has a clear responsibility in the current implementation');
 const stack=[['Frontend','Electron\nHTML, CSS, JavaScript\nReact Flow'],['Backend','Python, FastAPI\nPydantic\nUvicorn'],['Code analysis','Tree-sitter and ASTs\nNetworkX\nStatic dependency extraction'],['Artificial intelligence','OpenAI services\nSemantic embeddings\nHybrid retrieval and RAG'],['Testing','Pytest and Node.js\nDocker\nRestricted Fargate tasks'],['Cloud','ECS/Fargate, DynamoDB\nS3, SQS\nCloudWatch, Secrets Manager']];
 stack.forEach(([h,t],i)=>{const x=48+(i%3)*404,y=175+Math.floor(i/3)*226;rect(s,x,y,376,216);text(s,String(i+1).padStart(2,'0'),x+20,y+18,44,28,13,C.green,{font:F.code});heading(s,h,x+20,y+54,335,21);text(s,t,x+20,y+99,335,108,i===5?16:18);});
 footer(s,'Source: dependency manifests and application imports. React Flow powers the graph module, not the entire interface.');
}
// 6. Layered system architecture.
{
 const s=slide('Overall system architecture','Trusted analysis and restricted execution use separate processing boundaries');
 const ys=[175,268,365,478,568];const names=['Presentation','Application','Processing','External services','Infrastructure'];
 ys.forEach((y,i)=>{text(s,names[i],48,y+15,145,43,14,C.sage,{bold:true});if(i<4)line(s,205,y+79,1232,y+79);});
 const dev=node(s,'Developer',220,175,175,58);const electron=node(s,'Electron desktop',435,175,260,58);const api=node(s,'FastAPI backend',735,175,290,58,{accent:C.lime});
 arrow(s,dev,electron);arrow(s,electron,api);text(s,'HTTPS / REST',1050,187,180,30,14,C.sage,{font:F.code});
 const scan=node(s,'Scan worker',370,268,250,58);const coord=node(s,'Test coordinator',850,268,300,58);arrow(s,api,scan,'bottom','top');arrow(s,api,coord,'bottom','top');
 const proc=[['Acquire source',220,164],['Tree-sitter',414,164],['Graph + impact',608,174],['Retrieval + RAG',812,184],['Test engine',1026,190]].map(([t,x,w])=>node(s,t,x,365,w,74,{size:15.5}));
 arrow(s,proc[0],proc[1]);arrow(s,proc[1],proc[2]);arrow(s,scan,proc[0],'bottom','top');routedArrow(s,[[735,204],[710,204],[710,345],[904,345],[904,365]]);arrow(s,coord,proc[4],'bottom','top');
 const gh=node(s,'GitHub',250,478,245,55,{size:17});const ai=node(s,'OpenAI services',810,478,340,55,{size:17});arrow(s,gh,proc[0],'top','bottom');arrow(s,proc[3],ai,'bottom','top');arrow(s,ai,proc[4],'right','bottom');
 const infra=[['ECS/Fargate',220],['SQS jobs',425],['DynamoDB',630],['S3 artifacts',835],['Logs + secrets',1040]].map(([t,x])=>node(s,t,x,568,180,54,{size:14.5,accent:C.border}));
 footer(s,'Source: API, scan/test workers and infrastructure code. Infrastructure row provides shared hosted services; graph retrieval remains separate.');
}
// 7. Two-row execution sequence.
{
 const s=slide('End-to-end system workflow','Hosted scans run asynchronously; compatible knowledge indexes are reused');
 const labels=[['Submit URL','Electron or browser'],['Receive request','FastAPI queues cloud job'],['Acquire + scan','Temporary Git checkout'],['Parse source','Tree-sitter syntax trees'],['Extract evidence','Symbols and relationships'],['Build graph','Save graph artifact'],['Build / load index','Chunks and embeddings'],['Persist knowledge','Local JSON or S3'],['Open workspace','Search, Q&A, impact, tests']];
 const top=[],bottom=[];
 labels.forEach(([t,sub],i)=>{let x,y;if(i<5){x=48+i*243;y=185;}else{x=1020-(i-5)*300;y=385;}const w=212;const sh=rect(s,x,y,w,160,C.panel,i===8?C.lime:C.border);text(s,String(i+1).padStart(2,'0'),x+14,y+10,40,24,12,C.green,{font:F.code});text(s,t,x+14,y+42,w-28,53,16,C.white,{bold:true});text(s,sub,x+14,y+105,w-28,49,12.5,C.sage);(i<5?top:bottom).push(sh);});
 for(let i=0;i<4;i++)arrow(s,top[i],top[i+1]);arrow(s,top[4],bottom[0],'bottom','top');for(let i=0;i<3;i++)arrow(s,bottom[i],bottom[i+1],'left','right');
 text(s,'Persistence order',48,570,260,30,17,C.lime,{bold:true});text(s,'Analysis snapshot saves before the graph. The graph saves before embedding/index completion.',330,568,890,58,17);
 footer(s,'Source: cloud_worker.py. Local analysis is synchronous. Query-time cache checks can lazily rebuild missing or incompatible indexes.');
}
// 8. Static graph illustration.
{
 const s=slide('Static code analysis and knowledge graph','Current language families: Python, JavaScript and TypeScript');
 bullets(s,['Parse syntax without executing source','Extract functions, classes, methods and imports','Build NetworkX nodes and directed edges','Traverse dependencies and change impact'],48,185,440,310,19);
 text(s,'CONTAINS   IMPORTS\nCALLS      INHERITS',48,520,445,75,17,C.lime,{font:F.code});
 const repo=node(s,'Repository',770,174,240,65,{accent:C.lime});const billing=node(s,'billing.py',540,310,265,74,{size:17});const api=node(s,'api.py',944,310,265,74,{size:17});
 const payment=node(s,'process_payment()',540,472,265,76,{size:16});const handler=node(s,'handle_request()',944,472,265,76,{size:16});
 arrow(s,repo,billing,'bottom','top');arrow(s,repo,api,'bottom','top');arrow(s,billing,payment,'bottom','top');arrow(s,api,handler,'bottom','top');arrow(s,api,billing,'left','right',C.lime);arrow(s,handler,payment,'left','right',C.lime);
 text(s,'IMPORTS',820,317,112,30,12,C.lime,{font:F.code,align:'center'});text(s,'CALLS',820,486,112,30,12,C.lime,{font:F.code,align:'center'});text(s,'Illustrative dependency graph',540,583,670,27,14,C.sage,{align:'center'});
 footer(s,'Source: analyzer.py and graph.py. Resolution is heuristic; unresolved references and static test links do not establish runtime coverage.');
}
// 9. Two-pipeline RAG architecture.
{
 const s=slide('Semantic search and RAG architecture','Retrieved source context reaches the answer path through the shared orchestrator');
 text(s,'INDEXING',48,158,250,26,12,C.green,{font:F.code});
 const ix=[['Repository excerpts',48],['Bounded chunking',350],['Embedding generation',652],['Stored knowledge index',954]].map(([t,x])=>node(s,t,x,198,278,84,{size:16}));
 for(let i=0;i<3;i++)arrow(s,ix[i],ix[i+1]);
 text(s,'QUESTION',48,314,250,26,12,C.green,{font:F.code});
 const q=[['User question',48],['Query embedding',350],['Cosine + keyword ranks',652],['Relevant source chunks',954]].map(([t,x])=>node(s,t,x,352,278,84,{size:16}));
 for(let i=0;i<3;i++)arrow(s,q[i],q[i+1]);arrow(s,ix[3],q[2],'bottom','top');
 const lm=node(s,'Language model',652,520,278,78,{size:17});const answer=node(s,'Answer + references',954,520,278,78,{size:17,accent:C.lime});
 routedArrow(s,[[1093,436],[1093,485],[791,485],[791,520]]);routedArrow(s,[[187,436],[187,465],[622,465],[622,559],[652,559]]);arrow(s,lm,answer);
 text(s,'OpenAI: text-embedding-3-small, 512D\nOffline: local-hash-v1, 256D',48,502,540,65,16,C.sage,{font:F.code});
 text(s,'Hybrid ranking uses reciprocal rank fusion',48,585,560,29,15,C.green);
 footer(s,'Source: embedding, knowledge, retrieval and orchestrator services. Local/S3 JSON vectors, exact search, 400-chunk cap; no GraphRAG or vector DB.');
}
// 10. Testing branch and execution boundary.
{
 const s=slide('AI-powered automated testing','Python and JavaScript checks use existing suites or a bounded generation path');
 const a=node(s,'Repository analysis',48,219,220,91,{size:17});const detect=node(s,'Detect supported suites',322,219,240,91,{size:17});const existing=node(s,'Reuse existing tests',622,219,250,91,{size:17});const execute=node(s,'Restricted execution',970,219,262,155,{sub:'Local: Docker / Python\nCloud: Fargate / Python + JS',size:18,accent:C.lime});
 arrow(s,a,detect);arrow(s,detect,existing);arrow(s,existing,execute);text(s,'Suite found',582,181,270,28,13,C.green);
 const select=node(s,'Select source units',322,420,240,112,{size:17});const gen=node(s,'Generate + validate',622,420,250,112,{sub:'Source-linked loaders',size:17});
 arrow(s,detect,select,'bottom','top');text(s,'Runtime lacks suite',330,346,270,29,13,C.green);arrow(s,select,gen);arrow(s,gen,execute,'right','bottom');
 const results=node(s,'Passed / failed / review',970,456,262,85,{size:16});const history=node(s,'Persist test history',970,578,262,50,{size:16,accent:C.border});arrow(s,execute,results,'bottom','top');arrow(s,results,history,'bottom','top');
 text(s,'Generated failures require review',48,558,820,35,20,C.lime,{bold:true});text(s,'Cloud history spans scans of the same repository and retains tested revision evidence.',48,601,850,30,15,C.sage);
 footer(s,'Source: test coordinator, generation, sandbox and cloud history services. Runtime-level generation trigger; no universal coverage or dependency installation.');
}
// 11. AWS service roles and persistence.
{
 const s=slide('AWS deployment and database architecture','Hosted mode keeps repository processing and test execution off the desktop');
 rect(s,316,170,916,450,C.panel,C.border);text(s,'AWS CONFIGURATION IN THE REPOSITORY',340,183,870,30,12,C.orange,{font:F.code});
 const client=node(s,'Electron client',48,258,220,124,{sub:'HTTPS + shared team key',size:20,accent:C.lime});
 const api=node(s,'FastAPI on ECS',350,252,218,104,{size:17});const queue=node(s,'Scan SQS',640,252,190,104,{size:17});const worker=node(s,'Fargate scan worker',900,252,300,104,{size:17});routedArrow(s,[[268,320],[309,320],[309,304],[350,304]]);routedArrow(s,[[568,304],[640,304]]);routedArrow(s,[[830,304],[900,304]]);
 await icon(s,'ElasticContainerService',366,220,40);await icon(s,'SimpleQueueService',653,220,40);await icon(s,'Fargate',915,220,40);
 const db=node(s,'DynamoDB',350,420,218,115,{sub:'Metadata + history',size:18});const store=node(s,'Amazon S3',640,420,190,115,{sub:'Graphs + indexes\nReports + analyses',size:18});const tests=node(s,'Test SQS + coordinator',900,420,300,115,{sub:'Private restricted Fargate tasks',size:17});
 await icon(s,'DynamoDB',365,388,40);await icon(s,'SimpleStorageService',651,388,40);
 routedArrow(s,[[440,356],[440,420]]);routedArrow(s,[[1140,356],[1140,398],[850,398],[850,477],[830,477]]);routedArrow(s,[[500,356],[500,374],[1050,374],[1050,420]]);
 await icon(s,'CloudWatch',350,557,38);text(s,'CloudWatch logs',399,561,260,31,15);
 await icon(s,'SecretsManager',690,557,38);text(s,'Secrets Manager',740,561,330,31,15);
 text(s,'External services',48,448,220,31,15,C.green,{bold:true});text(s,'GitHub\nOpenAI',48,493,220,77,20);
 footer(s,'Source: cloud and test-stack configuration. Project records describe past live deployment checks; current deployment health was not independently checked.');
}
// 12. Honest screenshot placeholders and an editable, data-backed chart.
{
 const s=slide('Desktop application and experimental results','Recorded retrieval benchmark: 10 synthetic Python modules with paraphrased questions');
 ['Repository workspace','Interactive knowledge graph','Semantic search / Q&A','Automated testing results'].forEach((t,i)=>{const x=48+(i%2)*298,y=176+Math.floor(i/2)*191;rect(s,x,y,276,166,C.panel,C.border);text(s,t,x+15,y+16,246,45,15,C.white,{bold:true});text(s,'SCREENSHOT PLACEHOLDER',x+15,y+78,246,25,10,C.sage,{font:F.code,align:'center'});text(s,'Capture from the genuine application',x+15,y+114,246,39,12,C.sage,{align:'center'});});
 text(s,'Source-file retrieval',680,167,550,31,20,C.white,{bold:true,name:'Panel heading'});
 const chart=s.charts.add('bar',{position:{left:680,top:207,width:550,height:295},categories:['Hit@1','Hit@3'],series:[{name:'Hash',values:[.1,.2],valuesFormatCode:'0%',fill:C.sage},{name:'Semantic',values:[.8,.9],valuesFormatCode:'0%',fill:C.green},{name:'Hybrid',values:[.7,.9],valuesFormatCode:'0%',fill:C.lime}],barOptions:{direction:'column',grouping:'clustered',gapWidth:70},hasLegend:true,legend:{position:'bottom',overlay:false,textStyle:{typeface:F.body,fontSize:'12pt',fill:C.white}},chartFill:C.bg,plotAreaFill:C.bg,chartLine:{fill:'none',width:0},plotAreaLine:{fill:'none',width:0},xAxis:{textStyle:{typeface:F.body,fontSize:'13pt',fill:C.white},line:{fill:C.border,width:1}},yAxis:{min:0,max:1,majorUnit:.2,numberFormatCode:'0%',textStyle:{typeface:F.body,fontSize:'11pt',fill:C.sage},majorGridlines:{fill:C.border,width:1},line:{fill:'none',width:0}},dataLabels:{showValue:true,showSeriesName:false,showCategoryName:false,showPercent:false,showLegendKey:false,showBubbleSize:false,position:'outEnd',numberFormatCode:'0%',numberFormatSourceLinked:false,textStyle:{typeface:F.body,fontSize:'12pt',fill:C.white}}});
 table(s,[['MRR@5','Hash','Semantic','Hybrid'],['Recorded value','0.13','0.85','0.80']],680,530,550,74,[205,105,120,120],13);
 text(s,'File retrieval metrics, not overall answer accuracy',680,614,550,25,12,C.lime);
 footer(s,'Source: committed semantic retrieval experiment. First five distinct files are scored; synthetic fixture, no new paid rerun. Screenshot assets were unavailable.');
}
// 13. Industry fit without unsupported competitive gaps.
{
 const s=slide('Industry opportunity: CodeScene','A potential specialist partner for a focused proof of concept');
 const logoSvg=await fs.readFile(ASSETS+'/CodeScene.svg','utf8');s.images.add({svg:logoSvg,alt:'Official CodeScene wordmark from its website',position:{left:1010,top:45,width:220,height:43},fit:'contain'});
 text(s,'CodeScene combines Code Health and development hotspots to prioritize maintainability risks.',48,171,1184,64,20);
 table(s,[['Existing CodeScene capability','Complementary X-Ray workflow','Pilot question'],['Code Health and hotspots','Explain selected source and its callers','Can reviewers trace the evidence?'],['Change coupling and X-Ray','Explore static calls and imports','Which links add useful context?'],['PR reviews and CodeHealth MCP','Return contextual repository Q&A','Are the answers source-supported?'],['ACE refactoring and REST APIs','Suggest supported test candidates','Do reviewable checks help?']],48,261,1184,306,[400,460,324],16);
 text(s,'CodeScene already offers AI and integrations. Complementarity and customer demand need validation.',48,590,1184,48,17,C.lime);
 footer(s,'Official sources: CodeScene Code Health, integrations, coupling guidance and MCP/ACE documentation. codescene.com');
}
// 14. Proposed handoff, example and unmeasured benefit hypotheses.
{
 const s=slide('From Code Risk to Actionable Understanding','PROPOSED CodeScene integration; no existing partnership or implemented connector');
 const labels=[['High-risk component','CodeScene selects target'],['REST API adapter','New integration contract'],['Repository + source context','X-Ray analysis services'],['Explore + explain','Dependencies and evidence'],['Generate supported tests','Python / JavaScript units'],['Restricted execution','Docker or Fargate'],['Reviewable results','Cases, assumptions, revision'],['Return to CodeScene','Agreed result payload']];
 const ns=[];labels.forEach(([t,sub],i)=>{const x=i<4?48+i*309:975-(i-4)*309;const y=i<4?196:371;ns.push(node(s,t,x,y,257,112,{sub,size:16,accent:i===1?C.lime:C.border}));});
 for(let i=0;i<3;i++)arrow(s,ns[i],ns[i+1]);arrow(s,ns[3],ns[4],'bottom','top');for(let i=4;i<7;i++)arrow(s,ns[i],ns[i+1],'left','right');
 rect(s,48,505,1184,63);text(s,'Illustrative payment case',65,517,300,28,16,C.lime,{bold:true});text(s,'process_payment(): trace validation and ledger calls; review duplicate-payment and rounding checks',365,519,842,36,13.5,C.white,{font:F.code});
 text(s,'Benefits to test: refactoring context, onboarding and reduced test-preparation effort',48,584,1184,29,16,C.white);
 text(s,'Proposed model: API license, licensed analysis module or proof-of-concept partnership',48,616,1184,23,13.5,C.lime);
 footer(s,'This is a proposed integration. No existing partnership, implemented adapter or measured commercial benefit is claimed.');
}
// 15. Conclusion, scope and concise references.
{
 const s=slide('Conclusion and future scope','An integrated application for repository understanding and supported test evidence');
 heading(s,'Current project',48,177,550,24);heading(s,'Next development phase',680,177,550,24);
 bullets(s,['Static analysis and knowledge graphs','Semantic retrieval and RAG','AI-assisted supported test workflows','Desktop access and AWS persistence'],48,235,550,290,20);
 bullets(s,['Additional programming languages','Graph-assisted semantic retrieval','Individual user authentication','Broader real-world evaluation','Industry integration'],680,235,550,310,20);
 text(s,'Thank You',48,561,550,51,30,C.green,{bold:true,font:F.title});text(s,'Questions & Discussion',680,573,550,36,22,C.white);
 footer(s,'References: RepoCoder (EMNLP 2023), RepoBench (ICLR 2024), SWE-QA (ACL Findings 2026), CodeScene official documentation and repository sources.');
}

if(count!==15||p.slides.items.length!==15)throw new Error('Expected exactly 15 slides');
const notes=JSON.parse(await fs.readFile(OUT+'/slide_notes.json','utf8'));
if(notes.length!==15)throw new Error('Expected notes for every slide');
let md='# AI-Codebase X-Ray: speaking notes and viva guide\n\nBML Munjal University, Department of Computer Science and Engineering\n\nRepository baseline: `b44ec87a25bbf5e9df15ac362ed7d5f5409722ab` on 2 December 2026.\n\nEvidence categories: source-inspected implementation, repository-recorded deployment/benchmark evidence, and explicitly proposed integration/future work. No paid model calls or deployments were made for this presentation.\n\n';
for(let i=0;i<15;i++){
 const n=notes[i];const cues=['Explanation: '+n.explanation,'Technical concepts: '+n.concepts,'Actual implementation: '+n.implementation,'Limitations: '+n.limitations,...n.viva.map(([q,a],j)=>`Viva ${j+1}: ${q} Answer: ${a}`)];
 p.slides.getItem(i).speakerNotes.text=makeSpeakerNotesParagraphs({cues,sources:n.sources});
 md+=`## Slide ${i+1}: ${n.title}\n\n${n.explanation}\n\n**Technical concepts:** ${n.concepts}\n\n**Actual implementation:** ${n.implementation}\n\n**Limitations:** ${n.limitations}\n\n### Viva questions\n\n`+n.viva.map(([q,a],j)=>`${j+1}. **${q}** ${a}`).join('\n\n')+'\n\n### Sources\n\n'+n.sources.map(v=>'- '+v).join('\n')+'\n\n';
}
md+='## Remaining placeholders and verification limits\n\n- Slide 1: team members and faculty mentor.\n- Slide 12: four genuine-application screenshot placeholders.\n- Slide 11: cloud architecture verified in source; past deployment checks are repository records, not independently reverified current deployment health.\n- Slides 13-14: industry fit, adapter, partnership and commercial benefits are proposed.\n- Benchmark values are committed retrieval results on ten synthetic cases, not chatbot accuracy or a fresh paid rerun.\n- PowerPoint desktop execution was not tested. Rendering and structural checks do not certify cloud or model behavior.\n';
await fs.writeFile(OUT+'/AI_Codebase_XRay_Speaking_Notes.md',md);
await fs.writeFile(BUILD+'/presentation.json',JSON.stringify(p.toProto()));
await(await PresentationFile.exportPptx(p)).save(BUILD+'/candidate.pptx');
for(let i=0;i<15;i++){
 const png=await p.export({slide:p.slides.getItem(i),format:'png',scale:1.5});await fs.writeFile(BUILD+`/renders/slide-${i+1}.png`,new Uint8Array(await png.arrayBuffer()));
 const layout=await p.slides.getItem(i).export({format:'layout'});await fs.writeFile(BUILD+`/renders/slide-${i+1}.layout.json`,await layout.text());
}
await fs.writeFile(BUILD+'/build-summary.json',JSON.stringify({slides:count,slideSize:{width:1280,height:720},sources:notes.map((n,i)=>({slide:i+1,sources:n.sources})),placeholders:['Team member names','Faculty mentor','Four application screenshots'],benchmark:{hash:[.1,.2,.13],semantic:[.8,.9,.85],hybrid:[.7,.9,.8]}} ,null,2));
console.log('Built and rendered 15 editable slides with notes');
