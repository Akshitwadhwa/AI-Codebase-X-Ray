from pathlib import Path
import json,re,urllib.request

assets=Path(__file__).parent/'assets'
assets.mkdir(exist_ok=True)
urls={
 'SpaceGrotesk.ttf':'https://raw.githubusercontent.com/google/fonts/main/ofl/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf',
 'Inter.ttf':'https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf',
 'Fargate.svg':'https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/main/dist/Compute/Fargate.svg',
 'DynamoDB.svg':'https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/main/dist/Database/DynamoDB.svg',
 'S3.svg':'https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/main/dist/Storage/SimpleStorageService.svg',
 'SQS.svg':'https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/main/dist/ApplicationIntegration/SimpleQueueService.svg',
 'CloudWatch.svg':'https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/main/dist/ManagementGovernance/CloudWatch.svg',
 'SecretsManager.svg':'https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/main/dist/SecurityIdentityCompliance/SecretsManager.svg',
}
manifest={}
try:
 html=urllib.request.urlopen(urllib.request.Request('https://codescene.com',headers={'User-Agent':'Mozilla/5.0'}),timeout=25).read().decode()
 candidates=[u for u in re.findall(r'<img[^>]+src=[\"\']([^\"\']+)',html) if 'logo' in u.lower() and 'codescene' in u.lower()]
 print('logo candidates',candidates[:6])
 if candidates:
  u=candidates[0]
  if u.startswith('//'):u='https:'+u
  elif u.startswith('/'):u='https://codescene.com'+u
  ext='.svg' if '.svg' in u.lower() else '.png'
  urls['CodeScene'+ext]=u
except Exception as exc:print('CodeScene',type(exc).__name__)
for name,url in urls.items():
 try:
  data=urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=25).read()
  if len(data)>5_000_000:raise ValueError('Unexpected asset size')
  (assets/name).write_bytes(data);manifest[name]=url;print(name,len(data))
 except Exception as exc:print(name,type(exc).__name__,str(exc)[:80])
(assets/'sources.json').write_text(json.dumps(manifest,indent=2))
