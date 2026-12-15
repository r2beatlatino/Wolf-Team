"""Summarize private proxy streams without printing their contents."""
from pathlib import Path
import json,hashlib,sys
root=Path(sys.argv[1]) if len(sys.argv)>1 else sorted(Path(__file__).resolve().parent.glob('proxy-game-*'))[-1]
rows=[json.loads(line) for line in (root/'private-streams.jsonl').read_text().splitlines()]
flows={r['session']:r for r in rows if r['kind']=='flow'};result=[]
for session,flow in flows.items():
 item={'session':session,'pid':flow['pid'],'server_port':flow['server_port'],'directions':{}}
 for direction in ('client_to_server','server_to_client'):
  chunks=[r for r in rows if r['kind']=='data' and r['session']==session and r['direction']==direction]
  offset=0;data=bytearray();valid=True
  for chunk in chunks:
   part=bytes.fromhex(chunk['hex']);valid=valid and chunk['offset']==offset and chunk['bytes']==len(part);data.extend(part);offset+=len(part)
  item['directions'][direction]={'bytes':len(data),'chunks':len(chunks),'offsets_contiguous':valid,'sha256':hashlib.sha256(data).hexdigest()}
 result.append(item)
stops=[r for r in rows if r['kind']=='stopped']
summary={'flows':result,'connection_errors':[r.get('error') for r in rows if r['kind']=='connection_error'],'proxy_errors':[e for r in stops for e in r['errors']],'stopped':bool(stops),'scope':'Observed bytes passing through the forwarding proxy; not a standalone game server.'}
(root/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
