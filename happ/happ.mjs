import {createHash,createPublicKey,createPrivateKey,generateKeyPairSync,randomBytes,sign,verify} from 'node:crypto';
import {readFileSync,writeFileSync,statSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const alg='ml-dsa-65', tag=Buffer.from('HAP1'), max=65536;
const check=(ok,msg)=>{if(!ok)throw Error(msg)};
const H=(...a)=>createHash('sha256').update(Buffer.concat(a)).digest();
const txt=x=>Buffer.from(x,'ascii'), hx=x=>x.toString('hex');
function hex(x,n){check(typeof x==='string'&&x.length===n*2&&/^[0-9a-f]+$/.test(x),'invalid hex');return Buffer.from(x,'hex')}
function context(x){check(typeof x==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,63}$/.test(x),'invalid app or epoch');return frame(txt(x))}
function number(x){check(Number.isInteger(x)&&x>=0&&x<=0xffffffff,'invalid uint32');const b=Buffer.alloc(4);b.writeUInt32BE(x);return b}
const frame=x=>Buffer.concat([number(x.length),x]);
const pubder=k=>{check(k.asymmetricKeyType===alg,'wrong key algorithm');return k.export({type:'spki',format:'der'})};
function message(app,epoch,nonce,digest,keyid){return Buffer.concat([txt('TripleNode/happ/signed-entry/v1\0'),context(app),context(epoch),nonce,digest,keyid])}
export function signEntry(data,app,epoch,privateKey){
 const id=H(pubder(createPublicKey(privateKey))), nonce=randomBytes(32), digest=H(data);
 return {entry_sha256:hx(digest),nonce:hx(nonce),signer_sha256:hx(id),signature:hx(sign(null,message(app,epoch,nonce,digest,id),privateKey))};
}
function leaf(e,app,epoch,key) {
 check(e&&Object.keys(e).sort().join(',')==='entry_sha256,nonce,signature,signer_sha256','malformed entry');
 const id=H(pubder(key)),sig=hex(e.signature,3309),claimed=hex(e.signer_sha256,32);
 check(id.equals(claimed),'wrong trusted signer');
 const m=message(app,epoch,hex(e.nonce,32),hex(e.entry_sha256,32),id);
 check(verify(null,m,key,sig),'invalid entry signature');
 return H(txt('TripleNode/happ/leaf/v1\0'),frame(m),frame(sig));
}
const parent=(x,y)=>H(txt('TripleNode/happ/parent/v1\0'),x,y);
function payload(app,epoch,n,root){
 return Buffer.concat([tag,H(txt('TripleNode/happ/batch/v1\0'),context(app),context(epoch),number(n),root)]);
}
function tree(entries,app,epoch,key) {
 check(Array.isArray(entries)&&entries.length>0&&entries.length<=max,'invalid batch size');
 const first=entries.map(e=>[leaf(e,app,epoch,key),e]).sort((a,b)=>Buffer.compare(a[0],b[0]));
 for(let i=1;i<first.length;i++)check(!first[i][0].equals(first[i-1][0]),'duplicate signed entry');
 const rows=[first.map(x=>x[0])];
 while(rows.at(-1).length>1){const r=rows.at(-1),p=[];for(let i=0;i<r.length;i+=2)p.push(parent(r[i],r[i+1]??r[i]));rows.push(p)}
 return {rows,ordered:first.map(x=>x[1]),root:rows.at(-1)[0]};
}
export function build(entries,app,epoch,key){
 const t=tree(entries,app,epoch,key);
 return {version:'happ/1',app,epoch,entries:t.ordered,root:hx(t.root),payload:hx(payload(app,epoch,entries.length,t.root))};
}
export function prove(batch,index,key){
 const {app,epoch,entries}=batch,t=tree(entries,app,epoch,key);
 check(batch.version==='happ/1'&&batch.root===hx(t.root)&&batch.payload===hx(payload(app,epoch,entries.length,t.root)),'batch mismatch');
 check(Number.isInteger(index)&&index>=0&&index<entries.length,'invalid index');
 let i=index; const siblings=[];
 for(const row of t.rows.slice(0,-1)){siblings.push(hx(row[i^1]??row[i]));i=Math.floor(i/2)}
 return {version:'happ/1',app,epoch,count:entries.length,index,entry:t.ordered[index],siblings};
}
export function verifyEntry(proof,original,key,expectedPayload){
 const {app,epoch,count,index,entry,siblings}=proof;
 const expected=hex(expectedPayload,36);
 check(expected.subarray(0,4).equals(tag),'wrong checkpoint type');
 check(proof.version==='happ/1'&&Number.isInteger(count)&&count>0&&count<=max&&Number.isInteger(index)&&index>=0&&index<count,'bad proof dimensions');
 check(Array.isArray(siblings)&&siblings.length===Math.ceil(Math.log2(count)),'wrong proof length');
 check(hx(H(original))===entry?.entry_sha256,'entry bytes do not match');
 let d=leaf(entry,app,epoch,key),i=index,w=count;
 for(const sibling of siblings){
  const s=hex(sibling,32);
  if((i^1)>=w)check(s.equals(d),'noncanonical odd-node path');
  d=i%2?parent(s,d):parent(d,s);i=Math.floor(i/2);w=Math.ceil(w/2);
 }
 check(expected.equals(payload(app,epoch,count,d)),'proof does not match checkpoint');
 return {signature:'PASS',membership:'PASS',payload:hx(expected),chain_inclusion_verified:false,claim_truth_verified:false};
}
function read(p,n=32*1024*1024){check(typeof p==='string'&&statSync(p).isFile()&&statSync(p).size<=n,'input missing or too large');return readFileSync(p)}
const json=p=>JSON.parse(read(p));
const pub=p=>createPublicKey(read(p,16384));
const out=(p,v)=>writeFileSync(p,JSON.stringify(v,null,2)+'\n',{flag:'wx',mode:0o600});
function main([cmd,...a]){
 if(cmd==='keygen'&&a.length===2){
  const {publicKey,privateKey}=generateKeyPairSync(alg);
  writeFileSync(a[0],privateKey.export({type:'pkcs8',format:'pem'}),{flag:'wx',mode:0o600});
  writeFileSync(a[1],publicKey.export({type:'spki',format:'pem'}),{flag:'wx',mode:0o644});
 }else if(cmd==='sign'&&a.length===5){const [app,epoch,key,entry,dest]=a;out(dest,signEntry(read(entry),app,epoch,createPrivateKey(read(key,16384))))}
 else if(cmd==='batch'&&a.length>=5){const [app,epoch,key,dest,...entries]=a,b=build(entries.map(json),app,epoch,pub(key));out(dest,b);console.log(b.payload)}
 else if(cmd==='prove'&&a.length===4){const [m,index,key,dest]=a;out(dest,prove(json(m),Number(index),pub(key)))}
 else if(cmd==='verify'&&a.length===4){const [proof,entry,key,expected]=a;console.log(JSON.stringify(verifyEntry(json(proof),read(entry),pub(key),expected)))}
 else if(cmd==='payload'&&a.length===2){const [manifest,dest]=a,m=json(manifest);check(m.version==='happ/1','wrong manifest');const p=hex(m.payload,36);check(p.subarray(0,4).equals(tag),'wrong checkpoint type');writeFileSync(dest,p,{flag:'wx',mode:0o600})}
 else {console.log('happ.mjs: keygen PRIVATE PUBLIC | sign APP EPOCH PRIVATE ENTRY SIGNED | batch APP EPOCH PUBLIC MANIFEST SIGNED... | prove MANIFEST INDEX PUBLIC PROOF | verify PROOF ENTRY PUBLIC EXPECTED_PAYLOAD_HEX | payload MANIFEST BINARY_FILE');if(cmd!=='--help')process.exitCode=1}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){try{main(process.argv.slice(2))}catch(e){console.error('hApp receipt rejected: '+e.message);process.exitCode=1}}
