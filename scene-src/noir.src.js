/* Bnogram 3D stage: beans fall into a steel burr, and the grounds settle into the grind number on its plate. */
import * as THREE from 'three';

const V3 = THREE.Vector3, TAU = Math.PI * 2, clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), mix = (a, b, t) => a + (b - a) * t;
const smooth = t => { t = clamp(t); return t * t * (3 - 2 * t); }, rngOf = s => () => (s = (s * 16807) % 2147483647) / 2147483647;

/* ---------- one coffee bean: domed back, flat face, winding crease ---------- */
function beanGeometry(nu, nv) {
  const pos = [], cre = [], idx = [], n1 = x => Math.sin(x * 2.7 + .4) * .6 + Math.sin(x * 6.1 + 2) * .4, pw = (v, e) => Math.sign(v) * Math.pow(Math.abs(v), e);
  const put = (f, th) => {
    const s = Math.sin(f), c = Math.cos(f), cy = Math.cos(th), cz = Math.sin(th);
    let x = c * (1 + .03 * Math.sin(3 * th)), y = .735 * Math.pow(s, .93) * pw(cy, .97), z = cz > 0 ? .56 * Math.pow(s, .88) * Math.pow(cz, .96) : -.32 * Math.pow(s, .66) * Math.pow(-cz, .5), g = 0, o = 0;
    if (cz < .12) {
      const y0 = .075 * Math.sin(x * 2.5) + .022 * Math.sin(x * 7 + 1.2), d = y - y0, w = .046 * (1 + .5 * n1(x * 1.6)), E = smooth((s - .04) / .36), B = smooth((.12 - cz) / .4);
      g = Math.exp(-((d / w) ** 2)) * B * (.25 + .75 * E); o = Math.exp(-((d / (w * 1.9)) ** 2)) * B; const lip = Math.exp(-(((Math.abs(d) - .15) / .1) ** 2)) * E * B;
      z += .2 * g * (.35 + .65 * E) - .03 * lip;
    }
    const k = 1 + .022 * Math.sin(x * 4.1 + y * 5.3) * Math.sin(z * 6 + 1) + .012 * Math.sin(y * 11 + x * 3); z += .06 * x * x - .02; pos.push(x * k, y * k, z * k); cre.push(g, o);
  };
  put(1e-4, 0); for (let i = 1; i < nu; i++) for (let j = 0; j < nv; j++) { const t = j / nv * 2 - 1; put(i / nu * Math.PI, 1.5 * Math.PI + Math.PI * Math.sign(t) * Math.pow(Math.abs(t), 1.55)); } put(Math.PI - 1e-4, 0);
  const L = pos.length / 3 - 1, at = (i, j) => 1 + (i - 1) * nv + (j % nv);
  for (let j = 0; j < nv; j++) { idx.push(0, at(1, j), at(1, j + 1)); idx.push(L, at(nu - 1, j + 1), at(nu - 1, j)); for (let i = 1; i < nu - 1; i++) idx.push(at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j), at(i + 1, j + 1), at(i, j + 1)); }
  const G = new THREE.BufferGeometry(); G.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); G.setAttribute('aC', new THREE.Float32BufferAttribute(cre, 2)); G.setIndex(idx); G.computeVertexNormals(); return G;
}
const NOISE = `
float h31(vec3 p){p=fract(p*vec3(.1031,.1030,.0973));p+=dot(p,p.yxz+33.33);return fract((p.x+p.y)*p.z);}
float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*f*(f*(f*6.-15.)+10.);return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x),mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y),mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x),mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y),f.z);}`;

function studio(renderer, K) {                                              // soft boxes for the reflections
  const s = new THREE.Scene(), box = (w, h, x, y, z, c, k) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({color: new THREE.Color(c).multiplyScalar(k), side: THREE.DoubleSide})); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
  s.background = new THREE.Color(K.back); for (const b of K.boxes) box(...b);
  const p = new THREE.PMREMGenerator(renderer), t = p.fromScene(s, .025).texture; p.dispose(); return t;
}

const K = {back: 0x040404, boxes: [[10, 5, -7, 8, 5, 0xffffff, 8], [2, 12, 10, 3, -4, 0xeaf1ff, 9], [1.1, 10, -10, 1, -5, 0xfff0e0, 7], [7, 1.2, 2, 3, 11, 0xffffff, 5], [12, 3, 0, -9, 4, 0x8a8f96, .5]], key: [0xfff6ec, 2.5], rim: [0xf3f6ff, 1.9], low: [0x9aa3b0, .35], lift: [.0012, .0012, .0013], haze: [.0085, .0082, .0085], bloom: .16, grain: .014, vig: .42};
const ROAST = {none: [.0215, .0115, .0072], green: [.14, .135, .07], light: [.110, .058, .026], medium: [.0265, .0138, .0084], dark: [.0105, .0066, .0052]}, GLOSS = {none: [.4, .2], green: [.7, 0], light: [.58, .04], medium: [.4, .22], dark: [.27, .6]};

export function mount(canvas, opt = {}) {
  const R = new THREE.WebGLRenderer({canvas, antialias: false, alpha: false, powerPreference: 'high-performance', stencil: false}); R.setClearColor(0x000000, 1); R.toneMapping = THREE.NoToneMapping; R.outputColorSpace = THREE.LinearSRGBColorSpace;
  const small = !!opt.small, rnd = rngOf(opt.seed || 20261216), scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(28, 1, .5, 80), env = studio(R, K); scene.environment = env;
  const key = new THREE.DirectionalLight(...K.key); key.position.set(-5, 7, 6); scene.add(key); const rim = new THREE.DirectionalLight(...K.rim); rim.position.set(7, 3, -8); scene.add(rim); const low = new THREE.DirectionalLight(...K.low); low.position.set(0, -6, 4); scene.add(low);

  /* beans */
  const U = {uA: {value: new THREE.Color(...ROAST.none)}, uB: {value: new THREE.Color(...ROAST.none)}, uW: {value: 99}, uT: {value: 0}, uDim: {value: 1}, uSkin: {value: .6}};
  const skin = () => { const mat = new THREE.MeshPhysicalMaterial({color: 0xffffff, roughness: .46, metalness: 0, clearcoat: .12, clearcoatRoughness: .3, envMapIntensity: .42});
  mat.onBeforeCompile = s => {
    Object.assign(s.uniforms, U);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec2 aC;attribute float aS;varying vec3 vO,vW;varying vec2 vC;varying float vS;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvO=position;vC=aC;vS=aS;vW=(modelMatrix*instanceMatrix*vec4(position,1.)).xyz;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
uniform vec3 uA,uB;uniform float uW,uT,uDim,uSkin;varying vec3 vO,vW;varying vec2 vC;varying float vS;${NOISE}
float hgt(vec3 p){vec3 q=p+vS*17.;vec3 w=q+.22*vec3(vn(q*3.),vn(q*3.+5.),vn(q*3.+9.));float a=vn(w*vec3(1.9,6.2,6.2)),b=vn(w*vec3(4.2,13.,13.)),c=vn(q*vec3(17.,30.,30.)),d=vn(q*72.);
float r=1.-abs(2.*vn(w*vec3(1.6,5.2,5.2)+4.)-1.);float e=smoothstep(.62,1.02,abs(p.x));float an=atan(p.y,-p.z)*2.2;float k=1.-abs(2.*vn(vec3(an*2.1,length(p.yz)*2.2,vS*31.+p.x*.8))-1.);
return .058*a+.022*b+.0075*c+.0032*d-.016*r*r*r-.03*e*k*k*k*k;}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
float wave=smoothstep(0.,1.6,uW-length(vW.xy)+.5*vn(vW*1.3));vec3 base=mix(uA,uB,wave);vec3 q0=vO+vS*17.;
float tone=vn(q0*2.1)*.6+vn(q0*vec3(7.,16.,16.))*.4;base*=mix(.74,1.24,tone)*(.86+.28*fract(vS*7.31));
float tear=vn(q0*vec3(7.,22.,22.))*.65+vn(q0*vec3(16.,50.,50.))*.35;float skin=smoothstep(.45,.8,vC.x+.5*(tear-.5))*smoothstep(.3,.55,tear+.12)*uSkin;
base*=1.-.86*smoothstep(.1,.75,vC.y)*(1.-skin);base=mix(base,vec3(.34,.215,.10)*(.45+.85*vn(q0*vec3(12.,46.,46.))),skin*.85);
float flash=exp(-pow(uW-length(vW.xy)-.4,2.)*1.4)*step(uW,30.);diffuseColor.rgb=base*uDim+flash*base*1.8;`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
{vec3 px=dFdx(vO),py=dFdy(vO);float h0=hgt(vO),hx=hgt(vO+px)-h0,hy=hgt(vO+py)-h0;vec3 sx=dFdx(-vViewPosition),sy=dFdy(-vViewPosition),r1=cross(sy,normal),r2=cross(normal,sx);float det=dot(sx,r1);float k=.42*length(sx)/max(length(px),1e-6);vec3 gr=sign(det)*(hx*r1+hy*r2)*k;normal=normalize(abs(det)*normal-gr);}`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor=clamp(roughnessFactor+.22*(vn(vO*9.+vS*5.)-.5)+.3*vC.y,.12,1.);')
      .replace('#include <aomap_fragment>', '#include <aomap_fragment>\n{float ao=1.-.72*vC.y;reflectedLight.indirectDiffuse*=ao;reflectedLight.indirectSpecular*=ao*ao;reflectedLight.directSpecular*=ao;}');
      }; return mat; }, mat = skin();
  const NH = small ? 10 : 15, gB = beanGeometry(small ? 56 : 68, small ? 80 : 96), meshN = new THREE.InstancedMesh(gB, mat, NH), beans = []; meshN.frustumCulled = false; meshN.instanceMatrix.setUsage(THREE.DynamicDrawUsage); gB.setAttribute('aS', new THREE.InstancedBufferAttribute(Float32Array.from({length: NH}, () => rnd()), 1)); scene.add(meshN);
  /* a hand-placed stream above the burr */
  const shot = [[.28, .42, 1.3, .72], [-.78, 1.12, .8, .68], [.98, 1.42, .4, .7], [.02, 2.02, .1, .68], [-1.42, 2.42, -.45, .66], [1.62, 2.7, -.7, .66], [.5, 3.1, -.95, .64], [-.62, 3.55, -1.3, .64], [-2.15, 3.95, -2.0, .62], [2.3, 4.1, -2.2, .62], [.95, 4.5, -2.6, .6], [-1.7, 5.1, -3.0, .6], [-.35, 4.95, -3.1, .6], [2.5, 5.5, -3.6, .58], [.2, 6.1, -4.2, .56]];
  for (let i = 0; i < NH; i++) { const s = shot[i]; beans.push({i, p: new V3(s[0], s[1], s[2]), s: s[3], q: new THREE.Quaternion().setFromEuler(new THREE.Euler(rnd() * TAU, rnd() * TAU, rnd() * TAU)), ax: new V3(rnd() - .5, rnd() - .5, rnd() - .5).normalize(), w: mix(.08, .3, rnd()), ph: rnd() * TAU, up: 0, off: new V3, vel: new V3}); }
  beans[0].q.setFromEuler(new THREE.Euler(2.5, .3, .5)); beans[0].w = .16; beans[0].ax.set(.25, 1, .1).normalize();

  /* coffee grounds */
  const NG = small ? 4600 : 10500, shard = (() => { const g = new THREE.IcosahedronGeometry(1, 0), p = g.attributes.position, m = new Map(), r = rngOf(77); for (let i = 0; i < p.count; i++) { const k = [p.getX(i), p.getY(i), p.getZ(i)].map(v => v.toFixed(3)).join(); if (!m.has(k)) m.set(k, [mix(.62, 1.3, r()), mix(.6, 1.2, r()), mix(.5, 1.15, r())]); const f = m.get(k); p.setXYZ(i, p.getX(i) * f[0], p.getY(i) * f[1], p.getZ(i) * f[2]); } return g; })();
  const GG = new THREE.InstancedBufferGeometry(); GG.setAttribute('position', shard.attributes.position); GG.instanceCount = NG; const buf = (n, k) => { const a = new THREE.InstancedBufferAttribute(new Float32Array(NG * k), k); a.setUsage(THREE.DynamicDrawUsage); GG.setAttribute(n, a); return a; }, aA = buf('aA', 3), aB = buf('aB', 3), aV = buf('aV', 3), aR = buf('aR', 4), aK = buf('aK', 2);
  for (let i = 0; i < NG; i++) aK.setXY(i, rnd(), rnd());
  const W = {gT: {value: -1}, gS: {value: 1}, gTime: U.uT, gP: {value: new V3(99, 99, 0)}, gF: {value: 0}, gC: {value: new THREE.Color(...ROAST.medium)}, gN: {value: 1}};
  const gm = new THREE.MeshStandardMaterial({color: 0xffffff, roughness: .8, metalness: 0, flatShading: true, envMapIntensity: .42});
  gm.onBeforeCompile = s => {
    Object.assign(s.uniforms, W);
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
attribute vec3 aA,aB,aV;attribute vec4 aR;attribute vec2 aK;uniform float gT,gS,gTime,gF,gN;uniform vec3 gP;varying vec3 vG;
mat3 rot(vec3 a,float t){float c=cos(t),s=sin(t),o=1.-c;return mat3(o*a.x*a.x+c,o*a.x*a.y+a.z*s,o*a.z*a.x-a.y*s,o*a.x*a.y-a.z*s,o*a.y*a.y+c,o*a.y*a.z+a.x*s,o*a.z*a.x+a.y*s,o*a.y*a.z-a.x*s,o*a.z*a.z+c);}`)
      .replace('#include <begin_vertex>', `
float s1=clamp((gT-aR.x)/aR.y,0.,1.),e1=s1*s1*s1*(s1*(6.*s1-15.)+10.);vec3 p1=mix(aA+aV*(1.-exp(-3.*s1)),aB,e1);
float an=2.6*sin(3.14159*s1)*(1.-s1)*(1.-.4*aK.x);p1.xy=mat2(cos(an),sin(an),-sin(an),cos(an))*p1.xy;
p1+=.016*vec3(sin(gTime*1.1+aK.x*40.),cos(gTime*.9+aK.y*40.),sin(gTime*.7+aK.x*70.))*e1;
vec2 dv=p1.xy-gP.xy;float pf=exp(-dot(dv,dv)/.42)*gP.z*e1;p1.xy+=normalize(dv+1e-4)*pf*.62;p1.z+=pf*(.5+aK.x);
float fl=clamp(gF*1.5-aK.y*.5,0.,1.);p1.y-=fl*fl*(5.+5.*aK.x);p1.xz+=(aK-.5)*fl*2.2;
float sz=aR.z*gS*smoothstep(-.001,.05+.0*gN,(gT-aR.x))*step(aR.x,gT+gN*9.)*(1.-smoothstep(.55,1.,fl));
vec3 ax=normalize(vec3(aK.x-.5,aK.y-.5,fract(aK.x*13.7)-.5)+1e-3);vec3 transformed=rot(ax,aK.y*40.+(1.-e1)*(6.+9.*aK.x)+gTime*.05+pf*5.)*(position*sz)+p1;
vG=vec3(aK.x,aR.w,e1);`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nuniform vec3 gC;varying vec3 vG;').replace('#include <color_fragment>', '#include <color_fragment>\n{float t=fract(vG.x*91.7);vec3 c=gC*mix(.6,1.7,t*t);c=mix(c,vec3(.20,.12,.06),step(.976,fract(vG.x*37.3))*.5);diffuseColor.rgb=c*mix(.5,1.,vG.y);}');
  };
  const grounds = new THREE.Mesh(GG, gm); grounds.frustumCulled = false; grounds.visible = false; scene.add(grounds);

  /* the burr: a flat steel cutting ring, fine teeth outside, breakers inside, three screw holes */
  const ring = new THREE.Group(), turn = new THREE.Group(), steel = new THREE.Group(), RI = 2.62, RM = 2.98, RO = 3.60, RX = 4.34; scene.add(ring); ring.add(turn, steel);
  const BU = {uO: {value: 0}, uL: {value: 0}, uB: {value: 0}, uM: {value: 0}};
  const lathe = (p, m) => { const q = new THREE.Mesh(new THREE.LatheGeometry(p.map(a => new THREE.Vector2(...a)), small ? 160 : 256), m); q.rotation.x = Math.PI / 2; steel.add(q); return q; }, polished = new THREE.MeshStandardMaterial({color: 0xb9bcc0, metalness: 1, roughness: .2, envMapIntensity: 1.05});
  lathe([[RO, -.55], [RO, -.05], [RO - .05, .0]], polished); lathe([[RI + .05, 0], [RI, -.05], [RI, -.55]], polished);
  const tm = new THREE.MeshStandardMaterial({color: 0xc3c5c8, metalness: 1, roughness: .23, envMapIntensity: 1.1}); tm.onBeforeCompile = s => { Object.assign(s.uniforms, BU);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vR,vX,vY,vZ;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvR=position;vX=normalMatrix*vec3(1.,0.,0.);vY=normalMatrix*vec3(0.,1.,0.);vZ=normalMatrix*vec3(0.,0.,1.);');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
uniform float uB,uM;varying vec3 vR,vX,vY,vZ;float gAO=1.;${NOISE}
vec3 teeth(float r,float th,float N,float k,float w,float land,float d,float ps){float c=N/6.28318,u=c*(th+k*log(r)),f=fract(u),a=clamp(ps*c/r,.004,.3);float up=1./(1.-w-land),dn=-1./w;
float A=1.-w-land,B=1.-w;float g=mix(up,0.,smoothstep(A-a,A+a,f));g=mix(g,dn,smoothstep(B-a,B+a,f));g=mix(g,up,smoothstep(1.-a,1.,f));float h=f<A?f*up:(f<B?1.:(1.-f)/w);return vec3(g*d*c*k/r,g*d*c/r,h);}`)
      .replace('#include <normal_fragment_maps>', `{float r=length(vR.xy),th=atan(vR.y,vR.x),ps=max(length(dFdx(vR.xy)),length(dFdy(vR.xy)));vec2 er=vR.xy/r,et=vec2(-er.y,er.x);
float o=smoothstep(${RM.toFixed(2)}-ps,${RM.toFixed(2)}+ps,r),t1=clamp((${(RO - .05).toFixed(2)}-r)/${(RO - .05 - RM).toFixed(3)},0.,1.);
vec3 F=teeth(r,th,54.,.62,.2,.14,.035+.085*t1,ps),I=teeth(r,th,18.,1.15,.26,.1,.22*smoothstep(${(RM + .02).toFixed(2)},${(RI).toFixed(2)},r)+.05,ps);
vec3 q=mix(I,F,o);float st=exp(-pow((r-${RM.toFixed(2)})/.018,2.));vec2 g=er*(q.x+st*.9)+et*q.y;gAO=mix(.30,1.,smoothstep(.0,.55,q.z))*(1.-.35*st);
float be=1e3;vec2 bc=vec2(0.);for(int i=0;i<3;i++){float a=float(i)*2.0944+.52;vec2 c=vec2(cos(a),sin(a))*${(RM + .30).toFixed(2)};float d=length(vR.xy-c);if(d<be){be=d;bc=c;}}
float hole=1.-smoothstep(.150-ps,.150+ps,be),pit=1.-smoothstep(.082-ps,.082+ps,be);vec2 hd=(vR.xy-bc)/max(be,1e-3);g=mix(g,hd*1.1,hole);gAO=mix(gAO,mix(.9,.03,pit),hole);
float gr=vn(vec3(vR.xy*vec2(26.,190.)*mat2(er.x,et.x,er.y,et.y),2.))-.5;g+=er*gr*.05*(1.-hole);
g=mix(g,er*(sin(r*40.)*.02),uB);gAO=mix(gAO,.72,uB);vec3 no=normalize(vec3(-g,1.));normal=normalize(vX*no.x+vY*no.y+vZ*no.z);}`)
      .replace('#include <opaque_fragment>', `outgoingLight*=gAO;if(uB>.001){float r=length(vR.xy),a=atan(vR.y,vR.x)+uM;float ln=vn(vec3(r*120.,1.,1.))*.5+vn(vec3(r*34.,3.,7.))*.5;float h=pow(abs(cos((a-2.25)*.5)),34.)*1.25+pow(abs(cos((a-.62)*.5)),60.)*.95+pow(abs(cos((a+.95)*.5)),26.)*.55+pow(abs(cos((a+2.3)*.5)),90.)*.8+pow(abs(cos((a-1.4)*.5)),120.)*.35;outgoingLight=mix(outgoingLight,vec3(.78,.80,.84)*(.045+h*.62)*(.45+1.1*ln)*(1.-.35*exp(-pow((r-${RM.toFixed(2)})/.05,2.))),uB);}
#include <opaque_fragment>`); };
  steel.add(new THREE.Mesh(new THREE.RingGeometry(RI + .05, RO - .05, small ? 160 : 256, 1), tm));
  /* scale: hairline ticks and numerals on the dark, outside the steel */
  const face = document.createElement('canvas'); face.width = face.height = small ? 1400 : 2048; const ftex = new THREE.CanvasTexture(face); ftex.anisotropy = 8; ftex.colorSpace = THREE.SRGBColorSpace;
  const marks = new THREE.Mesh(new THREE.RingGeometry(RO + .03, RX, 160, 1), new THREE.MeshBasicMaterial({map: ftex, transparent: true, depthWrite: false})); { const u = marks.geometry.attributes.uv, p = marks.geometry.attributes.position; for (let i = 0; i < u.count; i++) u.setXY(i, p.getX(i) / RX / 2 + .5, p.getY(i) / RX / 2 + .5); } marks.position.z = .004; turn.add(marks);
  /* porcelain plate: lit from the upper left, shadow of the steel edge, soft shadow under the digits, two small words */
  const ink = document.createElement('canvas'); ink.width = ink.height = small ? 768 : 1024; const itex = new THREE.CanvasTexture(ink); itex.anisotropy = 4;
  const shown = document.createElement('canvas'); shown.width = shown.height = small ? 768 : 1024; { const x = shown.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, shown.width, shown.height); } const stex = new THREE.CanvasTexture(shown); stex.anisotropy = 4;
  const PK = {value: 0}, NS = {value: 0}, PA = {value: 0}, SW = {value: 0}, well = new THREE.Mesh(new THREE.CircleGeometry(RI + .03, 128), new THREE.ShaderMaterial({uniforms: {k: PK, L: BU.uL, m: {value: itex}, ns: NS, ph: {value: stex}, pa: PA, sw: SW}, vertexShader: 'varying vec2 p;void main(){p=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: `varying vec2 p;uniform float k,L,ns,pa,sw;uniform sampler2D m,ph;void main(){float r=length(p)/${RI.toFixed(2)};vec2 q=p-vec2(-1.1+L,1.3);float l=.13+.92*exp(-dot(q,q)*.115);float sh=smoothstep(-.02,.34,${(RI - .06).toFixed(2)}-length(p-vec2(.30,-.36)));l*=mix(.22,1.,sh);l*=1.-.22*smoothstep(.80,1.,r);
vec2 uv=p/${(2 * RI).toFixed(2)}+.5;float s1=texture2D(m,uv+vec2(-.012,.016)).r,ik=texture2D(m,uv).g;l*=1.-.62*s1*ns;vec3 c=vec3(.97,.955,.93)*l;c*=mix(vec3(1.),pow(texture2D(ph,uv).rgb,vec3(2.2)),pa);c*=1.+.55*exp(-pow((p.x*.94-p.y*.34-mix(-4.4,4.4,sw))/.40,2.))*step(.001,sw)*step(sw,.999);
c=mix(c,vec3(.05,.036,.028)*(.3+l),ik*ns);gl_FragColor=vec4(mix(vec3(.0016,.0015,.0015),c,k),1.);}`})); well.position.z = -.5; ring.add(well);
  /* the only red thing: a needle */
  const ptr = new THREE.Mesh(new THREE.BoxGeometry(.034, .70, .03), new THREE.MeshBasicMaterial({color: new THREE.Color(1.5, .035, .06)})); ptr.position.set(0, RO + .40, .05); ring.add(ptr);
  const T = {tF: {value: 0}, tA: {value: 0}, tB: {value: 0}, tO: {value: 0}}, A0 = RO + .13, A1 = RO + .41, arc = new THREE.Mesh(new THREE.RingGeometry(A0, A1, 220, 1), new THREE.ShaderMaterial({transparent: true, depthWrite: false, uniforms: T, vertexShader: 'varying vec2 vP;void main(){vP=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: `varying vec2 vP;uniform float tF,tA,tB,tO;void main(){float L=length(vP),a=fract(atan(vP.x,vP.y)/6.28318+1.),r=(L-${A0.toFixed(2)})/${(A1 - A0).toFixed(2)},px=fwidth(L),w=px/L/6.28318*1.2,y=fwidth(r);
float line=smoothstep(.5-.07-y,.5-.07+y,r)*(1.-smoothstep(.5+.07-y,.5+.07+y,r));vec4 c=vec4(1.,1.,1.,.26*line);float b=smoothstep(tA-w,tA+w,a)*(1.-smoothstep(tB-w,tB+w,a));float band=smoothstep(.16-y,.16+y,r)*(1.-smoothstep(.84-y,.84+y,r));c=mix(c,vec4(1.,1.,1.,.92),b*band);
float on=(1.-smoothstep(tF-w,tF+w,a))*step(a,.9985)*step(.0005,tF),thick=smoothstep(.30-y,.30+y,r)*(1.-smoothstep(.70-y,.70+y,r));c=mix(c,vec4(1.5,.035,.06,1.),on*thick);gl_FragColor=vec4(c.rgb,c.a*tO);}`})); arc.position.z = .01; ring.add(arc);

  /* picture: depth of field, glow, warm haze, film */
  const tri = new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3)), null), ortho = new THREE.Camera(), quad = new THREE.Scene(); tri.frustumCulled = false; quad.add(tri);
  const pass = (fs, u) => new THREE.ShaderMaterial({uniforms: u, depthTest: false, depthWrite: false, vertexShader: 'varying vec2 v;void main(){v=position.xy*.5+.5;gl_Position=vec4(position.xy,0.,1.);}', fragmentShader: 'varying vec2 v;' + fs}), HF = {type: THREE.HalfFloatType, depthBuffer: false}; let A, B, C, D, E;
  const P = {t: {value: null}, z: {value: null}, b: {value: null}, g: {value: null}, n: {value: .5}, f: {value: 80}, foc: {value: 15}, rng: {value: 3.2}, px: {value: new THREE.Vector2}, dir: {value: new THREE.Vector2}, c: {value: new THREE.Vector2(.5, .5)}, asp: {value: 1}, T: U.uT, dof: {value: 1}, rad: {value: .0195}, haze: {value: 1}, fade: {value: 0}};
  const pre = pass('uniform sampler2D t,z;uniform float n,f,foc,rng;uniform vec2 px;void main(){float K[4];vec3 c[4];float cm=0.,sky=0.;for(int i=0;i<4;i++){vec2 o=vec2(i&1,i>>1)-.5;float d=texture2D(z,v+o*px).x,e=n*f/(f-d*(f-n));c[i]=min(texture2D(t,v+o*px).rgb,vec3(14.));if(d>.99999){sky+=1.;K[i]=9.;}else{K[i]=clamp((e-foc)/rng,-1.,1.);cm=abs(K[i])>abs(cm)?K[i]:cm;}}if(sky>3.5){gl_FragColor=vec4(0.,0.,0.,2.);return;}vec4 s=vec4(0.);for(int i=0;i<4;i++){float w=exp(-9.*abs(K[i]-cm))/(1.+max(c[i].r,max(c[i].g,c[i].b)));s+=vec4(c[i],1.)*w;}gl_FragColor=vec4(s.rgb/max(s.a,1e-5),cm);}', P);
  const gather = pass('uniform sampler2D t;uniform vec2 px;uniform float asp,rad;vec4 at(vec2 p,ivec2 z){return texelFetch(t,clamp(ivec2(p*vec2(z)),ivec2(0),z-1),0);}void main(){ivec2 z=textureSize(t,0);vec4 c0=at(v,z);bool S0=c0.a>1.5;float R=S0?0.:abs(c0.a),w=1.,hit=0.;vec3 s=c0.rgb;const float G=2.39996;for(int i=1;i<34;i++){float r=sqrt(float(i)/33.),a=float(i)*G;vec4 c=at(v+vec2(cos(a)/asp,sin(a))*r*rad,z);bool S=c.a>1.5;float k=S?(S0?2.:R):(c.a<0.||S0?abs(c.a):min(c.a,R+.08)),q=smoothstep(r-.09,r+.05,k);s+=c.rgb*q;w+=q;if(!S)hit+=q;}gl_FragColor=vec4(s/w,S0?clamp(hit/5.,0.,1.):clamp(max(R,(w-1.)/18.),0.,1.));}', P);
  const tent = pass('uniform sampler2D t;uniform vec2 dir;void main(){vec4 s=vec4(0.);for(int y=-1;y<2;y++)for(int x=-1;x<2;x++){float w=(2.-abs(float(x)))*(2.-abs(float(y)));s+=texture2D(t,v+vec2(x,y)*dir)*w;}gl_FragColor=s/16.;}', P);
  const bright = pass('uniform sampler2D t;uniform vec2 px;void main(){vec3 s=vec3(0.);for(int i=0;i<4;i++){vec3 c=texture2D(t,v+(vec2(i&1,i>>1)-.5)*px*2.).rgb;float m=max(c.r,max(c.g,c.b));s+=min(c,vec3(2.6))*smoothstep(.9,2.6,m);}gl_FragColor=vec4(s*.25,1.);}', P);
  const blur = pass('uniform sampler2D t;uniform vec2 dir;void main(){vec3 s=vec3(0.);float w=0.;for(int i=-7;i<8;i++){float k=exp(-float(i*i)/22.);s+=texture2D(t,v+dir*float(i)).rgb*k;w+=k;}gl_FragColor=vec4(s/w,1.);}', P);
  const final = pass(`uniform sampler2D t,b,g;uniform vec2 c;uniform float asp,T,dof,haze,fade;
vec3 aces(vec3 x){return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);}
float n1(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233))+mod(T,9.)*7.13)*43758.5453);}
void main(){vec3 s=texture2D(t,v).rgb;vec4 q=texture2D(b,v);vec3 x=mix(s,q.rgb,smoothstep(.06,.34,q.a)*dof);vec3 gl=texture2D(g,v).rgb;
vec2 d=(v-c)*vec2(asp,1.);float r=length(d*vec2(.82,1.));float lit=dot(x,vec3(.33));x+=haze*vec3(${K.haze.map(q => q.toFixed(4))})*(exp(-r*r*3.2)+.45*exp(-pow(length(d-vec2(-.5,.6)),2.)*1.6))*(1.-.55*clamp(lit*3.,0.,1.));x+=vec3(${K.lift.map(q => q.toFixed(4))});
x+=gl*${K.bloom.toFixed(3)};x*=1.-${K.vig.toFixed(3)}*smoothstep(.45,1.25,length((v-.5)*vec2(asp*.72,1.)));x=aces(x*1.06);x=pow(x,vec3(1./2.2));x+=(n1(gl_FragCoord.xy)-.5)*${K.grain.toFixed(3)};gl_FragColor=vec4(x*fade,1.);}`, P);

  /* ---------- stage directions ---------- */
  const st = {phase: 'idle', t: 0, time: 0, num: '', roast: 'none', wave: 99, fall: 0, ringA: 0, ringT: 0, sc: 0, ang: 0, angT: 0, arcO: 0, arcT: 0, size: 1, sizeT: 1, fade: 0, done: null, cue: null, cx: .5, cy: .5, cxT: .5, cyT: .5, dist: 15, distT: 15, px: 0, py: 0, sx: 0, sy: 0, hold: 0, v: .16, phT: 0, gloss: GLOSS.none.slice(), glossT: GLOSS.none};
  const TILT = 1.04, DROP = -1.15, TQ = new THREE.Quaternion().setFromAxisAngle(new V3(1, 0, 0), -TILT), TM = new THREE.Matrix4().compose(new V3(0, DROP, 0), TQ, new V3(1, 1, 1)), SPAN = 4.42;
  const layout = () => opt.layout ? opt.layout() : {x: .5, y: .5, r: .4}; let w = 0, h = 0, scale = 1, dofOn = true;
  function size(force) {
    const cw = canvas.clientWidth || innerWidth, ch = canvas.clientHeight || innerHeight, pr = Math.min(opt.dpr || devicePixelRatio || 1, Math.sqrt((small ? 1.5e6 : 2.35e6) / (cw * ch))) * scale; const W2 = Math.round(cw * pr), H2 = Math.round(ch * pr); if (!force && W2 === w && H2 === h) return; R.setPixelRatio(1); R.setSize(W2, H2, false); alloc(W2, H2); }
  function alloc(W2, H2) {
    w = W2; h = H2;
    for (const q of [A, B, C, D, E]) q && q.dispose(); A = new THREE.WebGLRenderTarget(w, h, {type: THREE.HalfFloatType, samples: opt.samples == null ? 4 : opt.samples}); A.depthTexture = new THREE.DepthTexture(w, h); const hw = w >> 1, hh = h >> 1; B = new THREE.WebGLRenderTarget(hw, hh, HF); C = new THREE.WebGLRenderTarget(hw, hh, HF); D = new THREE.WebGLRenderTarget(w >> 2, h >> 2, HF); E = new THREE.WebGLRenderTarget(w >> 2, h >> 2, HF);
    P.px.value.set(1 / w, 1 / h); P.asp.value = w / h; cam.aspect = w / h;
  }
  const font = opt.font || '600 300px "Readex Pro", Alexandria, sans-serif'; let words = ['', ''];
  const wide = (x, t) => t === '∞' ? 560 : x.measureText(t).width, say = (x, t) => { if (t !== '∞') return x.fillText(t, 0, 0); x.save(); x.translate(0, -106); x.lineWidth = 60; x.lineJoin = 'round'; x.strokeStyle = x.fillStyle; x.beginPath(); x.moveTo(0, 0); for (const q of [1, -1]) { x.bezierCurveTo(q * 48, -66, q * 94, -88, q * 138, -88); x.bezierCurveTo(q * 196, -88, q * 234, -48, q * 234, 0); x.bezierCurveTo(q * 234, 48, q * 196, 88, q * 138, 88); x.bezierCurveTo(q * 94, 88, q * 48, 66, 0, 0); } x.closePath(); x.stroke(); x.restore(); };
  function inkDraw(g) {                                                  // red: soft shadow of the digits, green: the two words on the plate
    const x = ink.getContext('2d'), S = ink.width, u = S / (2 * RI); x.setTransform(1, 0, 0, 1, 0, 0); x.globalCompositeOperation = 'source-over'; x.shadowColor = 'transparent'; x.fillStyle = '#000'; x.fillRect(0, 0, S, S); x.globalCompositeOperation = 'lighter'; x.textAlign = 'center'; x.textBaseline = 'alphabetic';
    if (g) { x.save(); x.direction = 'ltr'; x.shadowColor = '#f00'; x.shadowBlur = .30 * u; x.shadowOffsetX = S * 2; x.translate(S / 2 - S * 2, S / 2); x.scale(g.s * u, g.s * u); x.translate(550 - g.cx, 320 - g.cy); x.scale(g.k, g.k); x.font = font; x.fillStyle = '#f00'; say(x, g.txt); x.restore(); }
    x.fillStyle = '#0f0'; x.direction = 'rtl'; x.font = `400 ${.30 * u}px "Readex Pro", "IBM Plex Sans Arabic", sans-serif`; x.fillText(words[0], S / 2, S / 2 - 1.62 * u); x.direction = 'ltr'; x.font = `400 ${(words[2] || .23) * u}px "Readex Pro", "IBM Plex Sans Arabic", sans-serif`; x.fillText(words[1], S / 2, S / 2 + 1.92 * u); itex.needsUpdate = true;
  }
  function glyph(txt) {                                                  // points inside the digits, deeper in the middle of a stroke
    const c = document.createElement('canvas'), x = c.getContext('2d', {willReadFrequently: true}); c.width = 1100; c.height = 420; x.font = font; x.textAlign = 'center'; x.textBaseline = 'alphabetic'; x.direction = 'ltr'; const k = Math.min(1, 980 / wide(x, txt)); x.setTransform(k, 0, 0, k, 550, 320); x.fillStyle = '#fff'; say(x, txt);
    const d = x.getImageData(0, 0, 1100, 420).data, on = [], Z = new Float32Array(1100 * 420); let x0 = 1e9, x1 = 0, y0 = 1e9, y1 = 0;
    for (let i = 0; i < Z.length; i++) Z[i] = d[i * 4 + 3] > 128 ? 1e3 : 0; for (let y = 1; y < 419; y++) for (let a = 1; a < 1099; a++) { const i = y * 1100 + a; if (Z[i]) Z[i] = Math.min(Z[i], Z[i - 1] + 1, Z[i - 1100] + 1, Z[i - 1101] + 1.41, Z[i - 1099] + 1.41); } for (let y = 418; y > 0; y--) for (let a = 1098; a > 0; a--) { const i = y * 1100 + a; if (Z[i]) { Z[i] = Math.min(Z[i], Z[i + 1] + 1, Z[i + 1100] + 1, Z[i + 1101] + 1.41, Z[i + 1099] + 1.41); on.push(i); x0 = Math.min(x0, a); x1 = Math.max(x1, a); y0 = Math.min(y0, y); y1 = Math.max(y1, y); } }
    const s = Math.min(3.95 / (x1 - x0), 2.2 / (y1 - y0)), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2; return {txt, k, s, cx, cy, n: on.length, area: on.length * s * s, at: i => { const q = on[i], a = q % 1100, b = q / 1100 | 0; return [(a + rnd() - cx) * s, (cy - b - rnd()) * s, Z[q] * s]; }};
  }
  function aim(txt) {
    const g = glyph(txt); st.g = g; inkDraw(g); for (let i = 0; i < NG; i++) {
      if (i % 61 === 0) { let a, q, X, Y; do { a = rnd() * TAU; q = mix(1.0, 2.25, Math.pow(rnd(), 1.5)); X = Math.cos(a) * q; Y = Math.sin(a) * q * .8; } while (Math.abs(X) < 1.05 && Math.abs(Y) > 1.25); aB.setXYZ(i, X, Y, mix(-.45, -.40, rnd())); aR.array[i * 4 + 2] = mix(.010, .027, rnd()); aR.array[i * 4 + 3] = .75; continue; }
      const p = g.at(rnd() * g.n | 0), th = .05 + Math.min(.30, p[2] * 1.25), f = Math.pow(rnd(), .5), z = th * f, big = Math.pow(rnd(), 3.0); aB.setXYZ(i, p[0], p[1], z - .44); aR.array[i * 4 + 2] = Math.min(mix(.019, .066, big), .017 + p[2] * .7); aR.array[i * 4 + 3] = clamp(.25 + z / th * .8, .12, 1);
    }
    st.k = clamp(Math.sqrt(g.area / 3.6), .86, 1.2); aB.needsUpdate = aR.needsUpdate = true;
  }
  function grind(txt, o = {}) {                                          // beans fall in, the burr runs, the number comes out
    st.num = txt; st.sizeT = st.size = o.size || 1; st.cue = o.cue || null; aim(txt); const n = beans.length, wait = st.ringA > .25 ? .5 : .12; let last = 0;
    [...beans].sort((a, b) => a.p.y - b.p.y).forEach((b, i) => { b.a0 = rnd() * TAU; b.r0 = 1.5; b.d = wait + .04 + i / n * .62 + rnd() * .16; b.T = mix(.86, 1.16, rnd()); b.rf = mix(.15, 1.25, Math.sqrt(rnd())); b.spin = mix(5.2, 7.4, rnd()); b.hit = b.d + b.T; last = Math.max(last, b.hit); b.a1 = b.a0 + b.spin; b.zf = mix(-.5, .5, rnd()); });
    for (let i = 0; i < NG; i++) { const b = beans[i % n], x = Math.cos(b.a1) * b.rf, y = Math.sin(b.a1) * b.rf, z = b.s * .5; p1.set(x + (rnd() - .5) * z * 1.6, y + (rnd() - .5) * z * 1.6, b.zf + (rnd() - .5) * z).applyMatrix4(TM); aA.setXYZ(i, p1.x, p1.y, p1.z); const v = 1 + rnd() * 2, a = rnd() * TAU; p1.set(-y * .8 + Math.cos(a) * v, x * .8 + Math.sin(a) * v, .6 + rnd() * 4.2).applyQuaternion(TQ); aV.setXYZ(i, p1.x, p1.y, p1.z); aR.array[i * 4] = b.hit - .05 + rnd() * .12; aR.array[i * 4 + 1] = mix(1.35, 2.25, rnd()); }
    aA.needsUpdate = aV.needsUpdate = aR.needsUpdate = true; grounds.visible = true; W.gF.value = 0; W.gN.value = 0; st.fall = 0; st.phase = 'grind'; st.t = 0; st.phT = 0; st.ringT = 1; st.runAt = wait * .55; st.ringAt = last + .12; st.end = last + 2.35; return new Promise(y => st.done = y);
  }
  function flow(txt, o = {}) {                                           // same grounds, new number
    if (o.size) st.sizeT = o.size; if (txt === st.num || !txt) return; if (st.phase !== 'num') { st.num = txt; if (st.phase === 'grind') aim(txt); return; }
    const old = aB.array.slice(); aim(txt); aA.array.set(old); for (let i = 0; i < NG; i++) { aV.setXYZ(i, (rnd() - .5) * 1.4, (rnd() - .5) * 1.4, rnd() * 1.6); aR.array[i * 4] = rnd() * .35; aR.array[i * 4 + 1] = mix(.8, 1.4, rnd()); } st.num = txt; aA.needsUpdate = aV.needsUpdate = aR.needsUpdate = true; W.gN.value = 1; st.t = 0; NS.value = Math.min(NS.value, .25);
  }
  function show(txt, o = {}) {
    if (st.phase === 'grind') { if (txt !== st.num) flow(txt, o); return; } if (st.phase === 'num') return flow(txt, o); st.sizeT = st.size = o.size || 1; aim(txt);
    for (let i = 0; i < NG; i++) { const a = rnd() * TAU, q = mix(.2, 2.3, Math.sqrt(rnd())); aA.setXYZ(i, Math.cos(a) * q, Math.sin(a) * q, mix(-.2, 1.3, rnd())); aV.setXYZ(i, 0, 0, 0); aR.array[i * 4] = .34 + rnd() * .42; aR.array[i * 4 + 1] = mix(.8, 1.4, rnd()); } aA.needsUpdate = aV.needsUpdate = aR.needsUpdate = true;
    st.num = txt; st.phase = 'num'; st.t = 0; st.phT = 0; W.gN.value = 0; W.gF.value = st.fall = 0; grounds.visible = true; st.ringT = 1;
  }
  function idle() { if (st.done) { const d = st.done; st.done = st.cue = null; d(); } st.phT = 0; st.ringT = 0; if (st.phase === 'idle' || st.phase === 'fall') return; st.phase = 'fall'; st.t = 0; st.num = ''; }
  function roast(c, rgb, now) {
    const k = ROAST[c] || ROAST.none, t = rgb && rgb.length === 3 ? rgb.map((v, i) => mix(k[i], clamp(v, .01, .6) * .30, .35)) : k; U.uA.value.copy(U.uB.value); U.uB.value.setRGB(...t); st.roast = c; st.wave = now ? 98.5 : 0; if (now) U.uA.value.copy(U.uB.value); st.glossT = GLOSS[c] || GLOSS.none; W.gC.value.setRGB(...t.map((v, i) => v * [.78, .74, .72][i] + [.0042, .0025, .0017][i])); st.skin = {light: .85, medium: .75, dark: .28, green: .8}[c] || .6;
  }
  function dial(o) {                                                     // hairline scale: o.ticks = [{a (deg), mj, t}]
    const x = face.getContext('2d'), S = face.width, r = v => v / RX * S / 2; x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, S, S); x.translate(S / 2, S / 2); x.lineCap = 'butt'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.direction = 'ltr'; x.font = `300 ${r(.27)}px "Readex Pro", sans-serif`;
    for (const t of o.ticks) { x.save(); x.rotate(t.a * Math.PI / 180); x.strokeStyle = `rgba(255,255,255,${t.mj ? .95 : .42})`; x.lineWidth = r(t.mj ? .022 : .016); x.beginPath(); x.moveTo(0, -r(RO + .11)); x.lineTo(0, -r(RO + (t.mj ? .33 : .22))); x.stroke(); if (t.t != null) { x.fillStyle = 'rgba(255,255,255,.96)'; x.fillText(t.t, 0, -r(RO + .53)); } x.restore(); } ftex.needsUpdate = true;
  }
  const api = {
    grind, flow, show, idle, roast, dial, get phase() { return st.phase; }, get num() { return st.num; }, turn: (d, now) => { st.angT = d * Math.PI / 180; if (now) st.ang = st.angT; }, ring: v => { st.ringT = v ? 1 : 0; },
    words: (a, b, z) => { if (words[0] === a && words[1] === b && words[2] === z) return; words = [a, b, z]; inkDraw(st.g); }, retype: () => { inkDraw(st.g); },
    plate: c => { if (!c) { st.phT = 0; return; } const x = shown.getContext('2d'); x.drawImage(c, 0, 0, shown.width, shown.height); stex.needsUpdate = true; st.phT = 1; }, sweep: () => { SW.value = .002; },
    timer: o => { if (!o) { st.arcT = 0; return; } st.arcT = 1; T.tF.value = o.f; T.tA.value = o.a; T.tB.value = o.b; }, pointer: (x, y, on) => { st.px = x; st.py = y; st.hold = on ? 1 : 0; },
    drag: (dx, dy, on) => { st.drag = on; if (on) { st.dx = clamp((st.dx || 0) + dx, -1.05, 1.05); st.dy = clamp((st.dy || 0) + dy, -.7, .7); } }, pause: v => { held = v; },
    poster: (W2, H2, l) => {                                             // one finished frame as plain pixels
      const k = {w, h, d: dofOn, rad: P.rad.value}, keep = {}; for (const q of ['cx', 'cy', 'dist', 'cxT', 'cyT', 'distT', 'sx', 'sy', 'ex', 'ey', 'dx', 'dy', 'px', 'py', 'hold', 'fade']) keep[q] = st[q]; alloc(W2, H2); dofOn = true; const D = SPAN / (l.r * 2 * Math.tan(cam.fov * Math.PI / 360)); Object.assign(st, {cx: l.x, cy: l.y, dist: D, cxT: l.x, cyT: l.y, distT: D, sx: 0, sy: 0, ex: 0, ey: 0, dx: 0, dy: 0, px: 0, py: 0, hold: 0, fade: 1}); P.rad.value = .0195 * l.r / .39; step(1e-5);
      const Q = new THREE.WebGLRenderTarget(W2, H2, {depthBuffer: false}), b = new Uint8Array(W2 * H2 * 4), o = new Uint8ClampedArray(W2 * H2 * 4); render(Q); R.readRenderTargetPixels(Q, 0, 0, W2, H2, b); Q.dispose(); for (let y = 0; y < H2; y++) o.set(b.subarray((H2 - 1 - y) * W2 * 4, (H2 - y) * W2 * 4), y * W2 * 4); for (let i = 3; i < o.length; i += 4) o[i] = 255;
      alloc(k.w, k.h); dofOn = k.d; P.rad.value = k.rad; Object.assign(st, keep); step(1e-5); render(); lastT = acc = cnt = 0; skip = 30; return new ImageData(o, W2, H2);
    }, place: now => { const l = layout(); P.rad.value = Math.max(.011, Math.min(.0215, .0195 * l.r / .39)); st.cxT = l.x; st.cyT = l.y; st.distT = SPAN / (l.r * 2 * Math.tan(cam.fov * Math.PI / 360)); if (now) { st.cx = l.x; st.cy = l.y; st.dist = st.distT; } }, resize: () => { size(); api.place(); }, revive: () => { scene.environment = studio(R, K); itex.needsUpdate = ftex.needsUpdate = stex.needsUpdate = true; for (const a of [aA, aB, aV, aR, aK]) a.needsUpdate = true; size(true); api.place(true); lastT = acc = cnt = 0; skip = 40; }, quality: q => { scale = q.scale || scale; if (q.dof != null) dofOn = q.dof; size(true); }, step, render, st, renderer: R, dispose: () => { run = false; R.dispose(); }
  };
  const M4 = new THREE.Matrix4, q1 = new THREE.Quaternion, p1 = new V3, s1 = new V3, ray = new V3, zero = new V3;
  const cue = n => { if (st.cue) st.cue(n); };
  function step(dt) {
    st.time += dt; st.t += dt; U.uT.value = st.time; const ease = r => 1 - Math.exp(-dt * r), go = (v, t, r) => mix(v, t, ease(r)); st.fade = Math.min(1, st.fade + dt * .9); P.fade.value = smooth(st.fade);
    for (const [a, b] of [['cx', 'cxT'], ['cy', 'cyT'], ['dist', 'distT']]) st[a] = go(st[a], st[b], 3.2); st.arcO = go(st.arcO, st.arcT, 5); st.size = go(st.size, st.sizeT, 3); st.sx = go(st.sx, st.px, 3); st.sy = go(st.sy, st.py, 3); PA.value = go(PA.value, st.phT, st.phT ? 3.4 : 6); if (SW.value > 0) { SW.value += dt / 1.25; if (SW.value >= 1) SW.value = 0; }
    if (st.wave < 98) { st.wave += dt * 7.5; if (st.wave > 20) st.wave = 99; } U.uW.value = st.wave; st.gloss = st.gloss.map((v, i) => go(v, st.glossT[i], 2)); mat.roughness = st.gloss[0]; mat.clearcoat = st.gloss[1]; U.uSkin.value = go(U.uSkin.value, st.skin || .6, 2);
    if (st.phase === 'grind') {
      W.gT.value = st.t; if (st.runAt && st.t > st.runAt) { st.runAt = 0; cue('run'); } if (st.ringAt && st.t > st.ringAt) { st.ringAt = 0; cue('face'); }
      if (st.t > st.end) { st.phase = 'num'; st.t = 9; const d = st.done; st.done = st.cue = null; d && d(); }
    } else if (st.phase === 'num') W.gT.value = st.t; else if (st.phase === 'fall') { st.fall = Math.min(1, st.fall + dt / 1.5); W.gF.value = st.fall; if (st.fall >= 1) { st.phase = 'idle'; grounds.visible = false; } }
    W.gS.value = st.size * (st.k || 1);
    /* the burr: tipped back while it waits and cuts, square to the lens once there is something to read */
    const cutting = st.phase === 'grind' && st.ringAt > 0, face1 = cutting ? 0 : st.ringT; st.ringA = go(st.ringA, face1, 2.7); const rv = smooth(st.ringA), tl = 1 - rv; st.ang = go(st.ang, st.angT, 2.6); turn.rotation.z = st.ang + tl * 1.2; ring.rotation.x = -TILT * tl; ring.position.y = DROP * tl; ring.updateMatrix();
    const vT = cutting && !st.runAt ? 9 : mix(.16, .035, rv); st.v = go(st.v, vT, vT > 1 ? 2 : 1.5); steel.rotation.z -= st.v * dt; BU.uB.value = smooth((st.v - 1.6) / 3.2); BU.uM.value = steel.rotation.z; BU.uL.value = st.sx * .5 + Math.sin(st.time * .25) * .12;
    const read = st.phase === 'num' || (st.phase === 'grind' && !cutting); st.sc = go(st.sc, read && !st.arcT ? 1 : 0, 4); const on = smooth(rv * 2 - 1) * st.sc; ptr.scale.y = Math.max(.001, on); ptr.visible = on > .01; marks.visible = on > .01; marks.material.opacity = on; T.tO.value = rv * st.arcO; arc.visible = T.tO.value > .01; PK.value = smooth(rv * 1.7 - .7) * (1 - smooth(st.arcO)); NS.value = go(NS.value, st.phase === 'num' && st.t > .9 || (st.phase === 'grind' && st.t > st.end - .9) ? 1 : 0, st.phase === 'fall' ? 7 : 2.6);
    st.yaw = go(st.yaw || 0, st.ringT ? -.16 : -.10, 1.6); if (!st.drag) { st.dx = go(st.dx || 0, 0, 1.5); st.dy = go(st.dy || 0, 0, 1.5); } st.ex = go(st.ex || 0, st.dx, 9); st.ey = go(st.ey || 0, st.dy, 9); const a = st.yaw + st.ex + st.sx * .15 + .04 * Math.sin(st.time * .23), b0 = .5 * Math.abs(st.yaw) + st.ey + st.sy * .09 + .025 * Math.sin(st.time * .31 + 1), d = st.dist; cam.position.set(Math.sin(a) * d, Math.sin(b0) * d, Math.cos(a) * Math.cos(b0) * d); cam.lookAt(zero); cam.setViewOffset(w, h, (.5 - st.cx) * w, (.5 - st.cy) * h, w, h); cam.updateMatrixWorld(); P.c.value.set(st.cx, 1 - st.cy); P.foc.value = d - mix(1.5, 0, rv); P.rng.value = d * mix(.62, .5, rv);
    ray.set(st.px, st.py, .5).unproject(cam).sub(cam.position).normalize(); const tt = -cam.position.z / ray.z; W.gP.value.set(cam.position.x + ray.x * tt, cam.position.y + ray.y * tt, go(W.gP.value.z, st.hold && st.phase === 'num' ? 1 : 0, 5));
    /* beans: hover above the burr, wait out of frame while the plate is in use, fall when it grinds */
    const away = st.phase === 'num' || (st.phase !== 'grind' && st.ringT);
    for (const b of beans) {
      let k = b.s; q1.setFromAxisAngle(b.ax, st.time * b.w + b.ph); p1.copy(b.p); p1.y += .17 * Math.sin(st.time * .42 + b.ph); p1.x += .12 * Math.sin(st.time * .33 + b.ph * 2.1);
      if (st.hold && st.phase === 'idle' && !st.ringT) { const dx = p1.x - W.gP.value.x, dy = p1.y - W.gP.value.y, f = Math.exp(-(dx * dx + dy * dy) / 2.2) * .9; b.vel.x += dx * f * dt * 3; b.vel.y += dy * f * dt * 3; } b.vel.multiplyScalar(Math.exp(-dt * 2.2)); b.off.addScaledVector(b.vel, dt * 2).multiplyScalar(Math.exp(-dt * .8)); p1.add(b.off);
      if (st.phase === 'num') b.up = 1; else if (st.phase !== 'grind') b.up = clamp(b.up + (away ? dt / .8 : -dt / (1.25 + b.i * .045))); p1.y += (9.5 + 1.8 * Math.max(0, -b.p.y)) * smooth(b.up);
      if (st.phase === 'grind') { const s = clamp((st.t - b.d) / b.T), e = s * s * (2.2 - 1.2 * s), an = b.a0 + b.spin * Math.pow(s, 1.7), rr = mix(b.r0, b.rf, e); s1.set(Math.cos(an) * rr, Math.sin(an) * rr, mix(3.4, b.zf, e)).applyMatrix4(TM); p1.lerp(s1, smooth(s * 1.5)); q1.setFromAxisAngle(b.ax, st.time * b.w + b.ph + s * s * 9); k *= mix(1, .62, e); if (st.t > b.hit) k = 0; } else if (st.phase === 'num') k = 0;
      q1.multiply(b.q); s1.setScalar(Math.max(k, 1e-4)); M4.compose(p1, q1, s1); meshN.setMatrixAt(b.i, M4);
    }
    meshN.instanceMatrix.needsUpdate = true;
  }
  const blit = (m, to) => { tri.material = m; R.setRenderTarget(to); R.render(quad, ortho); };
  function render(out) {
    R.setRenderTarget(A); R.clear(); R.render(scene, cam); P.t.value = A.texture; P.z.value = A.depthTexture; P.n.value = cam.near; P.f.value = cam.far; blit(pre, B); P.t.value = B.texture; blit(bright, D); for (let i = 0; i < 2; i++) { P.t.value = D.texture; P.dir.value.set((1.1 + i * 1.5) / D.width, 0); blit(blur, E); P.t.value = E.texture; P.dir.value.set(0, (1.1 + i * 1.5) / D.height); blit(blur, D); }
    if (dofOn) { P.t.value = B.texture; blit(gather, C); P.t.value = C.texture; P.dir.value.set(1.3 / C.width, 1.3 / C.height); blit(tent, B); P.t.value = B.texture; P.dir.value.set(2.1 / C.width, 2.1 / C.height); blit(tent, C); } P.t.value = A.texture; P.b.value = dofOn ? C.texture : B.texture; P.g.value = D.texture; P.dof.value = dofOn ? 1 : 0; blit(final, out || null);
  }
  let held = false, run = !opt.manual, lastT = 0, acc = 0, cnt = 0, skip = 20, bad = 0;
  function loop(t) { if (!run) return; requestAnimationFrame(loop); if (document.hidden || held) { lastT = 0; return; } const dt = lastT ? (t - lastT) / 1000 : .016; lastT = t; for (let left = Math.min(dt, .5); left > 1e-4; left -= .05) step(Math.min(left, .05)); render(); if (skip > 0) { skip--; return; } if (dt < 1.5) { acc += dt; cnt++; } if (cnt >= 45 || acc > 2.5) { const f = acc / cnt; acc = cnt = 0; if (f <= .14) bad = 0; if (f > .027) { if (scale > .62) api.quality({scale: scale * .8}); else if (dofOn) api.quality({dof: false}); else if (opt.slow && f > .14) { if (++bad > 1) { run = false; opt.slow(); return; } } skip = f > .1 ? 3 : 15; } } }
  size(true); api.place(true); if (run) requestAnimationFrame(loop); return api;
}
export const supported = () => { try { const c = document.createElement('canvas'), g = c.getContext('webgl2'); return !!(g && g.getExtension('EXT_color_buffer_float') || g && g.getExtension('EXT_color_buffer_half_float')); } catch { return false; } };
