import {generateKeyPairSync,createPublicKey,createHash,sign,verify,randomBytes} from 'node:crypto';
import {writeFileSync} from 'node:fs';
const H=x=>createHash('sha256').update(x).digest();
const der=k=>k.export({type:'spki',format:'der'});
const phrase=x=>{if(!/^[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,63}$/.test(x))throw Error('invalid scope');return Buffer.from(x,'ascii')};
function statement(app,network,ed,pq,nonce){
 if(ed.asymmetricKeyType!=='ed25519'||pq.asymmetricKeyType!=='ml-dsa-65'||nonce.length!==32)throw Error('bad key binding');
 return Buffer.concat([Buffer.from('TripleNode/happ/key-binding/v1\0'),phrase(app),Buffer.from([0]),phrase(network),Buffer.from([0]),H(der(ed)),H(der(pq)),nonce]);
}
export function checkBinding({app,network,edPub,pqPub,nonce,edSig,pqSig},externalAgent,expectedApp,expectedNetwork){
 if(app!==expectedApp||network!==expectedNetwork)throw Error('wrong scope');
 const pk=x=>{if(typeof x!=='string'||x.length>8192||!/^[0-9a-f]+$/.test(x)||x.length%2)throw Error('invalid public key');return createPublicKey({key:Buffer.from(x,'hex'),type:'spki',format:'der'})};
 const ed=pk(edPub),pq=pk(pqPub);
 if(!der(ed).equals(der(externalAgent)))throw Error('wrong external agent key');
 function bytes(x,n){if(typeof x!=='string'||x.length!==n*2||!/^[0-9a-f]+$/.test(x))throw Error('bad hex');return Buffer.from(x,'hex')}
 const m=statement(app,network,ed,pq,bytes(nonce,32));
 if(!(verify(null,m,ed,bytes(edSig,64))&&verify(null,m,pq,bytes(pqSig,3309))))throw Error('key binding signatures rejected');
 return true;
}
const app='demo.happ',network='synthetic-no-holochain-conductor',nonce=randomBytes(32),hx=x=>x.toString('hex');
const ed=generateKeyPairSync('ed25519'),pq=generateKeyPairSync('ml-dsa-65');
const m=statement(app,network,ed.publicKey,pq.publicKey,nonce);
const binding={app,network,edPub:hx(der(ed.publicKey)),pqPub:hx(der(pq.publicKey)),nonce:hx(nonce),edSig:hx(sign(null,m,ed.privateKey)),pqSig:hx(sign(null,m,pq.privateKey))};
if(!checkBinding(binding,ed.publicKey,app,network))throw Error('valid cross-signature rejected');
const other=generateKeyPairSync('ml-dsa-65');
const rejects=(fn)=>{try{fn()}catch{return}throw Error('negative test accepted')};
rejects(()=>checkBinding({...binding,pqPub:hx(der(other.publicKey))},ed.publicKey,app,network));
rejects(()=>checkBinding(binding,ed.publicKey,app,'wrong-network'));
rejects(()=>checkBinding(binding,generateKeyPairSync('ed25519').publicKey,app,network));
if(process.argv[2])writeFileSync(process.argv[2],JSON.stringify(binding,null,2)+'\n',{flag:'wx'});
console.log('PASS: two genuine signatures; wrong agent, PQ key substitution and wrong network rejected (not a Lair integration)');
