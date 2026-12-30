import{r as e}from"./rolldown-runtime-BLXQ4ufn.js";import{n as t,t as n}from"./react-DLHR_e9N.js";import{a as _e,f as i,m as a,n as o,o as s,p as c,r as l,u}from"./Select-BP-ho9eM.js";import{t as d}from"./params-C6mgwOLD.js";import{r as f}from"./registry-B7sxWLQ2.js";import{A as p,B as m,F as h,I as g,J as _,K as v,L as y,M as b,N as x,O as S,P as C,R as w,a as T,f as E,g as D,j as O,u as ee,v as k,w as A,z as j}from"./meta-MHSxdN_i.js";import{B as M,D as N,E as te,F as ne,H as re,I as ie,P as ae,S as oe,T as se,g as P,h as ce,o as F,r as le,s as ue,v as I}from"./ui-xfCnd1sV.js";import{$ as de,$r as fe,$t as pe,A as me,An as he,Ar as ge,At as r,B as ve,Bn as L,Br as ye,Bt as R,C as be,Cn as xe,Ct as Se,D as z,Dn as Ce,Dr as we,Dt as Te,E as Ee,En as B,Et as et,F as V,Fn as H,Fr as tt,Ft as nt,G as rt,Gr as it,Gt as at,H as ot,Hr as st,Ht as ct,I as lt,Ir as ut,It as dt,J as ft,Jr as pt,Jt as mt,K as ht,Kr as gt,Kt as _t,L as vt,Lr as yt,Lt as bt,M as xt,Mn as St,Mr as Ct,Mt as U,N as wt,Nn as Tt,Nr as Et,O as en,On as tn,Or as nn,Ot as rn,P as an,Pr as on,Pt as sn,Q as cn,Qr as ln,Qt as un,R as dn,Rr as no,S as pn,Si as mn,Sn as hn,Sr,St as fr,T as ho,Tn,Tt as W,U as Co,Ur as So,Ut as Sn,V as Cn,Vt as yo,W as es,Wr as En,Wt as er,X as tr,Xr as nr,Xt as rr,Y as ir,Yr as ar,Yt as or,Z as sr,Zr as cr,Zt as lr,_ as ur,_i,_n,_r,_t as mr,a as hr,ai,at as pr,b as go,bi,bn,br,bt as di,c as Cr,ci,cn as Tr,ct as Er,d as da,di as G,dt as ao,ei,en as Ea,et as Eo,f as ha,fi,fn,ft as wr,g as ra,gi,gn,gr,gt as ya,h as sa,hi,hn as lo,ht as dr,i as mo,ii,in as ts,it as xi,j as Si,jn as Ci,jt as wi,k as Ti,kn as Ei,kr as ea,kt as ta,l as na,li,ln as ia,lt as aa,m as oa,mi,mn as ca,mt as la,n as ua,ni,nn as fa,nt as pa,o as ma,oi,on as ga,ot as _a,p as va,pi,pn as ba,pt as xa,q as Sa,qr as Ca,qt as wa,r as Ta,ri,rn as eo,rt as K,s as to,si,sn as ro,st as io,ti,tn as oo,tt as so,u as co,ui,un as uo,ut as fo,v as po,vi,vn,vr,vt as _o,w as vo,wn,wt as bo,x as xo,xi as q,xn,xr,xt as wo,y as To,yi,yn,yr,yt as ns,z as rs,zn as is,zt as as}from"./places-xBjo69j7.js";import{A as os,D as ss}from"./scenario-9cNYezKu.js";import{n as cs,r as ls,t as us}from"./files-B8oelLSp.js";import{r as ds}from"./client-BciURfzf.js";import{s as fs}from"./colour-CY1CKWAo.js";import{t as ps}from"./jsx-runtime-DXfvUiC4.js";import{t as ms}from"./errand-BdNufJ3j.js";import{t as hs}from"./flow-BjeSNdsy.js";import{a as gs}from"./lineage-Di3pwecX.js";import{n as _s,r as vs}from"./links-Bld0ER-5.js";import{a as ys,n as bs,t as xs}from"./watch-7TXgPJf7.js";var J=e(t(),1),Ss=[4,8,16],Cs=n()(()=>({week:null,playing:!1,held:!1,speed:8})),ws=1e3/31;function Ts(e,t,n=()=>Cs.getState().speed){let r=0,i=performance.now(),a=o=>{if(r=requestAnimationFrame(a),o-i<ws)return;let s=Math.min((o-i)/1e3,.25),{week:c}=Cs.getState();if(i=o,c===null)return;let l=Math.min(c+s*n(),e);Cs.setState({week:l}),l===e&&(cancelAnimationFrame(r),t())};return r=requestAnimationFrame(a),()=>cancelAnimationFrame(r)}var Es=()=>Cs.setState({week:null,playing:!1,held:!1});function ec(){let e=null,t=!1,n=null,r=null;function i(t,a){r=e.requestAnimationFrame(i),n(t,a)}return{start:function(){t!==!0&&n!==null&&e!==null&&(r=e.requestAnimationFrame(i),t=!0)},stop:function(){e!==null&&e.cancelAnimationFrame(r),t=!1},setAnimationLoop:function(e){n=e},setContext:function(t){e=t}}}function tc(e){let t=new WeakMap;function n(e,t){return e.start-t.start}return{get:function(e){return e.isInterleavedBufferAttribute&&(e=e.data),t.get(e)},remove:function(n){n.isInterleavedBufferAttribute&&(n=n.data);let r=t.get(n);r&&(e.deleteBuffer(r.buffer),t.delete(n))},update:function(r,i){if(r.isInterleavedBufferAttribute&&(r=r.data),r.isGLBufferAttribute){let e=t.get(r);(!e||e.version<r.version)&&t.set(r,{buffer:r.buffer,type:r.type,bytesPerElement:r.elementSize,version:r.version});return}let a=t.get(r);if(a===void 0)t.set(r,function(t,n){let r=t.array,i=t.usage,a=r.byteLength,o=e.createBuffer(),s;if(e.bindBuffer(n,o),e.bufferData(n,r,i),t.onUploadCallback(),r instanceof Float32Array)s=e.FLOAT;else if(typeof Float16Array<`u`&&r instanceof Float16Array)s=e.HALF_FLOAT;else if(r instanceof Uint16Array)s=e.UNSIGNED_SHORT;else if(r instanceof Int16Array)s=e.SHORT;else if(r instanceof Uint32Array)s=e.UNSIGNED_INT;else if(r instanceof Int32Array)s=e.INT;else if(r instanceof Int8Array)s=e.BYTE;else if(r instanceof Uint8Array)s=e.UNSIGNED_BYTE;else if(r instanceof Uint8ClampedArray)s=e.UNSIGNED_BYTE;else throw Error(`THREE.WebGLAttributes: Unsupported buffer data format: `+r);return{buffer:o,type:s,bytesPerElement:r.BYTES_PER_ELEMENT,version:t.version,size:a}}(r,i));else if(a.version<r.version){if(a.size!==r.array.byteLength)throw Error(`THREE.WebGLAttributes: The size of the buffer attribute's array buffer does not match the original size. Resizing buffer attributes is not supported.`);(function(t,r,i){let a=r.array,o=r.updateRanges;if(e.bindBuffer(i,t),o.length===0)e.bufferSubData(i,0,a);else{o.sort(n);let t=0;for(let e=1;e<o.length;e++){let n=o[t],r=o[e];r.start<=n.start+n.count+1?n.count=Math.max(n.count,r.start+r.count-n.start):(++t,o[t]=r)}o.length=t+1;for(let t=0,n=o.length;t<n;t++){let n=o[t];e.bufferSubData(i,n.start*a.BYTES_PER_ELEMENT,a,n.start,n.count)}r.clearUpdateRanges()}r.onUploadCallback()})(a.buffer,r,i),a.version=r.version}}}}var Y={alphahash_fragment:`#ifdef USE_ALPHAHASH
	if ( diffuseColor.a < getAlphaHashThreshold( vPosition ) ) discard;
#endif`,alphahash_pars_fragment:`#ifdef USE_ALPHAHASH
	const float ALPHA_HASH_SCALE = 0.05;
	float hash2D( vec2 value ) {
		return fract( 1.0e4 * sin( 17.0 * value.x + 0.1 * value.y ) * ( 0.1 + abs( sin( 13.0 * value.y + value.x ) ) ) );
	}
	float hash3D( vec3 value ) {
		return hash2D( vec2( hash2D( value.xy ), value.z ) );
	}
	float getAlphaHashThreshold( vec3 position ) {
		float maxDeriv = max(
			length( dFdx( position.xyz ) ),
			length( dFdy( position.xyz ) )
		);
		float pixScale = 1.0 / ( ALPHA_HASH_SCALE * maxDeriv );
		vec2 pixScales = vec2(
			exp2( floor( log2( pixScale ) ) ),
			exp2( ceil( log2( pixScale ) ) )
		);
		vec2 alpha = vec2(
			hash3D( floor( pixScales.x * position.xyz ) ),
			hash3D( floor( pixScales.y * position.xyz ) )
		);
		float lerpFactor = fract( log2( pixScale ) );
		float x = ( 1.0 - lerpFactor ) * alpha.x + lerpFactor * alpha.y;
		float a = min( lerpFactor, 1.0 - lerpFactor );
		vec3 cases = vec3(
			x * x / ( 2.0 * a * ( 1.0 - a ) ),
			( x - 0.5 * a ) / ( 1.0 - a ),
			1.0 - ( ( 1.0 - x ) * ( 1.0 - x ) / ( 2.0 * a * ( 1.0 - a ) ) )
		);
		float threshold = ( x < ( 1.0 - a ) )
			? ( ( x < a ) ? cases.x : cases.y )
			: cases.z;
		return clamp( threshold , 1.0e-6, 1.0 );
	}
#endif`,alphamap_fragment:`#ifdef USE_ALPHAMAP
	diffuseColor.a *= texture2D( alphaMap, vAlphaMapUv ).g;
#endif`,alphamap_pars_fragment:`#ifdef USE_ALPHAMAP
	uniform sampler2D alphaMap;
#endif`,alphatest_fragment:`#ifdef USE_ALPHATEST
	#ifdef ALPHA_TO_COVERAGE
	diffuseColor.a = smoothstep( alphaTest, alphaTest + fwidth( diffuseColor.a ), diffuseColor.a );
	if ( diffuseColor.a == 0.0 ) discard;
	#else
	if ( diffuseColor.a < alphaTest ) discard;
	#endif
#endif`,alphatest_pars_fragment:`#ifdef USE_ALPHATEST
	uniform float alphaTest;
#endif`,aomap_fragment:`#ifdef USE_AOMAP
	float ambientOcclusion = ( texture2D( aoMap, vAoMapUv ).r - 1.0 ) * aoMapIntensity + 1.0;
	#if defined( STANDARD )
		reflectedLight.indirectDiffuse *= computeMultiBounceOcclusion( ambientOcclusion, material.diffuseContribution );
	#else
		reflectedLight.indirectDiffuse *= ambientOcclusion;
	#endif
	#if defined( USE_CLEARCOAT ) 
		clearcoatSpecularIndirect *= computeSpecularOcclusion( saturate( dot( geometryClearcoatNormal, geometryViewDir ) ), ambientOcclusion, material.clearcoatRoughness );
	#endif
	#if defined( USE_SHEEN ) 
		sheenSpecularIndirect *= ambientOcclusion;
	#endif
	#if defined( STANDARD )
		float dotNV = saturate( dot( geometryNormal, geometryViewDir ) );
		float specularOcclusion = computeSpecularOcclusion( dotNV, ambientOcclusion, material.roughness );
		reflectedLight.indirectSpecular *= computeMultiBounceOcclusion( specularOcclusion, material.specularColorBlended );
	#endif
#endif`,aomap_pars_fragment:`#ifdef USE_AOMAP
	uniform sampler2D aoMap;
	uniform float aoMapIntensity;
#endif`,batching_pars_vertex:`#ifdef USE_BATCHING
	#if ! defined( GL_ANGLE_multi_draw )
	#define gl_DrawID _gl_DrawID
	uniform int _gl_DrawID;
	#endif
	uniform highp sampler2D batchingTexture;
	uniform highp usampler2D batchingIdTexture;
	mat4 getBatchingMatrix( const in float i ) {
		int size = textureSize( batchingTexture, 0 ).x;
		int j = int( i ) * 4;
		int x = j % size;
		int y = j / size;
		vec4 v1 = texelFetch( batchingTexture, ivec2( x, y ), 0 );
		vec4 v2 = texelFetch( batchingTexture, ivec2( x + 1, y ), 0 );
		vec4 v3 = texelFetch( batchingTexture, ivec2( x + 2, y ), 0 );
		vec4 v4 = texelFetch( batchingTexture, ivec2( x + 3, y ), 0 );
		return mat4( v1, v2, v3, v4 );
	}
	float getIndirectIndex( const in int i ) {
		int size = textureSize( batchingIdTexture, 0 ).x;
		int x = i % size;
		int y = i / size;
		return float( texelFetch( batchingIdTexture, ivec2( x, y ), 0 ).r );
	}
#endif
#ifdef USE_BATCHING_COLOR
	uniform sampler2D batchingColorTexture;
	vec4 getBatchingColor( const in float i ) {
		int size = textureSize( batchingColorTexture, 0 ).x;
		int j = int( i );
		int x = j % size;
		int y = j / size;
		return texelFetch( batchingColorTexture, ivec2( x, y ), 0 );
	}
#endif`,batching_vertex:`#ifdef USE_BATCHING
	mat4 batchingMatrix = getBatchingMatrix( getIndirectIndex( gl_DrawID ) );
#endif`,begin_vertex:`vec3 transformed = vec3( position );
#ifdef USE_ALPHAHASH
	vPosition = vec3( position );
#endif`,beginnormal_vertex:`vec3 objectNormal = vec3( normal );
#ifdef USE_TANGENT
	vec3 objectTangent = vec3( tangent.xyz );
#endif`,bsdfs:`float G_BlinnPhong_Implicit( ) {
	return 0.25;
}
float D_BlinnPhong( const in float shininess, const in float dotNH ) {
	return RECIPROCAL_PI * ( shininess * 0.5 + 1.0 ) * pow( dotNH, shininess );
}
vec3 BRDF_BlinnPhong( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in vec3 specularColor, const in float shininess ) {
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNH = saturate( dot( normal, halfDir ) );
	float dotVH = saturate( dot( viewDir, halfDir ) );
	vec3 F = F_Schlick( specularColor, 1.0, dotVH );
	float G = G_BlinnPhong_Implicit( );
	float D = D_BlinnPhong( shininess, dotNH );
	return F * ( G * D );
} // validated`,iridescence_fragment:`#ifdef USE_IRIDESCENCE
	const mat3 XYZ_TO_REC709 = mat3(
		 3.2404542, -0.9692660,  0.0556434,
		-1.5371385,  1.8760108, -0.2040259,
		-0.4985314,  0.0415560,  1.0572252
	);
	vec3 Fresnel0ToIor( vec3 fresnel0 ) {
		vec3 sqrtF0 = sqrt( fresnel0 );
		return ( vec3( 1.0 ) + sqrtF0 ) / ( vec3( 1.0 ) - sqrtF0 );
	}
	vec3 IorToFresnel0( vec3 transmittedIor, float incidentIor ) {
		return pow2( ( transmittedIor - vec3( incidentIor ) ) / ( transmittedIor + vec3( incidentIor ) ) );
	}
	float IorToFresnel0( float transmittedIor, float incidentIor ) {
		return pow2( ( transmittedIor - incidentIor ) / ( transmittedIor + incidentIor ));
	}
	vec3 evalSensitivity( float OPD, vec3 shift ) {
		float phase = 2.0 * PI * OPD * 1.0e-9;
		vec3 val = vec3( 5.4856e-13, 4.4201e-13, 5.2481e-13 );
		vec3 pos = vec3( 1.6810e+06, 1.7953e+06, 2.2084e+06 );
		vec3 var = vec3( 4.3278e+09, 9.3046e+09, 6.6121e+09 );
		vec3 xyz = val * sqrt( 2.0 * PI * var ) * cos( pos * phase + shift ) * exp( - pow2( phase ) * var );
		xyz.x += 9.7470e-14 * sqrt( 2.0 * PI * 4.5282e+09 ) * cos( 2.2399e+06 * phase + shift[ 0 ] ) * exp( - 4.5282e+09 * pow2( phase ) );
		xyz /= 1.0685e-7;
		vec3 rgb = XYZ_TO_REC709 * xyz;
		return rgb;
	}
	vec3 evalIridescence( float outsideIOR, float eta2, float cosTheta1, float thinFilmThickness, vec3 baseF0 ) {
		vec3 I;
		float iridescenceIOR = mix( outsideIOR, eta2, smoothstep( 0.0, 0.03, thinFilmThickness ) );
		float sinTheta2Sq = pow2( outsideIOR / iridescenceIOR ) * ( 1.0 - pow2( cosTheta1 ) );
		float cosTheta2Sq = 1.0 - sinTheta2Sq;
		if ( cosTheta2Sq < 0.0 ) {
			return vec3( 1.0 );
		}
		float cosTheta2 = sqrt( cosTheta2Sq );
		float R0 = IorToFresnel0( iridescenceIOR, outsideIOR );
		float R12 = F_Schlick( R0, 1.0, cosTheta1 );
		float T121 = 1.0 - R12;
		float phi12 = 0.0;
		if ( iridescenceIOR < outsideIOR ) phi12 = PI;
		float phi21 = PI - phi12;
		vec3 baseIOR = Fresnel0ToIor( clamp( baseF0, 0.0, 0.9999 ) );		vec3 R1 = IorToFresnel0( baseIOR, iridescenceIOR );
		vec3 R23 = F_Schlick( R1, 1.0, cosTheta2 );
		vec3 phi23 = vec3( 0.0 );
		if ( baseIOR[ 0 ] < iridescenceIOR ) phi23[ 0 ] = PI;
		if ( baseIOR[ 1 ] < iridescenceIOR ) phi23[ 1 ] = PI;
		if ( baseIOR[ 2 ] < iridescenceIOR ) phi23[ 2 ] = PI;
		float OPD = 2.0 * iridescenceIOR * thinFilmThickness * cosTheta2;
		vec3 phi = vec3( phi21 ) + phi23;
		vec3 R123 = clamp( R12 * R23, 1e-5, 0.9999 );
		vec3 r123 = sqrt( R123 );
		vec3 Rs = pow2( T121 ) * R23 / ( vec3( 1.0 ) - R123 );
		vec3 C0 = R12 + Rs;
		I = C0;
		vec3 Cm = Rs - T121;
		for ( int m = 1; m <= 2; ++ m ) {
			Cm *= r123;
			vec3 Sm = 2.0 * evalSensitivity( float( m ) * OPD, float( m ) * phi );
			I += Cm * Sm;
		}
		return max( I, vec3( 0.0 ) );
	}
#endif`,bumpmap_pars_fragment:`#ifdef USE_BUMPMAP
	uniform sampler2D bumpMap;
	uniform float bumpScale;
	vec2 dHdxy_fwd() {
		vec2 dSTdx = dFdx( vBumpMapUv );
		vec2 dSTdy = dFdy( vBumpMapUv );
		float Hll = bumpScale * texture2D( bumpMap, vBumpMapUv ).x;
		float dBx = bumpScale * texture2D( bumpMap, vBumpMapUv + dSTdx ).x - Hll;
		float dBy = bumpScale * texture2D( bumpMap, vBumpMapUv + dSTdy ).x - Hll;
		return vec2( dBx, dBy );
	}
	vec3 perturbNormalArb( vec3 surf_pos, vec3 surf_norm, vec2 dHdxy, float faceDirection ) {
		vec3 vSigmaX = normalize( dFdx( surf_pos.xyz ) );
		vec3 vSigmaY = normalize( dFdy( surf_pos.xyz ) );
		vec3 vN = surf_norm;
		vec3 R1 = cross( vSigmaY, vN );
		vec3 R2 = cross( vN, vSigmaX );
		float fDet = dot( vSigmaX, R1 ) * faceDirection;
		vec3 vGrad = sign( fDet ) * ( dHdxy.x * R1 + dHdxy.y * R2 );
		return normalize( abs( fDet ) * surf_norm - vGrad );
	}
#endif`,clipping_planes_fragment:`#if NUM_CLIPPING_PLANES > 0
	vec4 plane;
	#ifdef ALPHA_TO_COVERAGE
		float distanceToPlane, distanceGradient;
		float clipOpacity = 1.0;
		#pragma unroll_loop_start
		for ( int i = 0; i < UNION_CLIPPING_PLANES; i ++ ) {
			plane = clippingPlanes[ i ];
			distanceToPlane = - dot( vClipPosition, plane.xyz ) + plane.w;
			distanceGradient = fwidth( distanceToPlane ) / 2.0;
			clipOpacity *= smoothstep( - distanceGradient, distanceGradient, distanceToPlane );
			if ( clipOpacity == 0.0 ) discard;
		}
		#pragma unroll_loop_end
		#if UNION_CLIPPING_PLANES < NUM_CLIPPING_PLANES
			float unionClipOpacity = 1.0;
			#pragma unroll_loop_start
			for ( int i = UNION_CLIPPING_PLANES; i < NUM_CLIPPING_PLANES; i ++ ) {
				plane = clippingPlanes[ i ];
				distanceToPlane = - dot( vClipPosition, plane.xyz ) + plane.w;
				distanceGradient = fwidth( distanceToPlane ) / 2.0;
				unionClipOpacity *= 1.0 - smoothstep( - distanceGradient, distanceGradient, distanceToPlane );
			}
			#pragma unroll_loop_end
			clipOpacity *= 1.0 - unionClipOpacity;
		#endif
		diffuseColor.a *= clipOpacity;
		if ( diffuseColor.a == 0.0 ) discard;
	#else
		#pragma unroll_loop_start
		for ( int i = 0; i < UNION_CLIPPING_PLANES; i ++ ) {
			plane = clippingPlanes[ i ];
			if ( dot( vClipPosition, plane.xyz ) > plane.w ) discard;
		}
		#pragma unroll_loop_end
		#if UNION_CLIPPING_PLANES < NUM_CLIPPING_PLANES
			bool clipped = true;
			#pragma unroll_loop_start
			for ( int i = UNION_CLIPPING_PLANES; i < NUM_CLIPPING_PLANES; i ++ ) {
				plane = clippingPlanes[ i ];
				clipped = ( dot( vClipPosition, plane.xyz ) > plane.w ) && clipped;
			}
			#pragma unroll_loop_end
			if ( clipped ) discard;
		#endif
	#endif
#endif`,clipping_planes_pars_fragment:`#if NUM_CLIPPING_PLANES > 0
	varying vec3 vClipPosition;
	uniform vec4 clippingPlanes[ NUM_CLIPPING_PLANES ];
#endif`,clipping_planes_pars_vertex:`#if NUM_CLIPPING_PLANES > 0
	varying vec3 vClipPosition;
#endif`,clipping_planes_vertex:`#if NUM_CLIPPING_PLANES > 0
	vClipPosition = - mvPosition.xyz;
#endif`,color_fragment:`#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )
	diffuseColor *= vColor;
#endif`,color_pars_fragment:`#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )
	varying vec4 vColor;
#endif`,color_pars_vertex:`#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA ) || defined( USE_INSTANCING_COLOR ) || defined( USE_BATCHING_COLOR )
	varying vec4 vColor;
#endif`,color_vertex:`#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA ) || defined( USE_INSTANCING_COLOR ) || defined( USE_BATCHING_COLOR )
	vColor = vec4( 1.0 );
#endif
#ifdef USE_COLOR_ALPHA
	vColor *= color;
#elif defined( USE_COLOR )
	vColor.rgb *= color;
#endif
#ifdef USE_INSTANCING_COLOR
	vColor.rgb *= instanceColor.rgb;
#endif
#ifdef USE_BATCHING_COLOR
	vColor *= getBatchingColor( getIndirectIndex( gl_DrawID ) );
#endif`,common:`#define PI 3.141592653589793
#define PI2 6.283185307179586
#define PI_HALF 1.5707963267948966
#define RECIPROCAL_PI 0.3183098861837907
#define RECIPROCAL_PI2 0.15915494309189535
#define EPSILON 1e-6
#ifndef saturate
#define saturate( a ) clamp( a, 0.0, 1.0 )
#endif
#define whiteComplement( a ) ( 1.0 - saturate( a ) )
float pow2( const in float x ) { return x*x; }
vec3 pow2( const in vec3 x ) { return x*x; }
float pow3( const in float x ) { return x*x*x; }
float pow4( const in float x ) { float x2 = x*x; return x2*x2; }
float max3( const in vec3 v ) { return max( max( v.x, v.y ), v.z ); }
float average( const in vec3 v ) { return dot( v, vec3( 0.3333333 ) ); }
highp float rand( const in vec2 uv ) {
	const highp float a = 12.9898, b = 78.233, c = 43758.5453;
	highp float dt = dot( uv.xy, vec2( a,b ) ), sn = mod( dt, PI );
	return fract( sin( sn ) * c );
}
#ifdef HIGH_PRECISION
	float precisionSafeLength( vec3 v ) { return length( v ); }
#else
	float precisionSafeLength( vec3 v ) {
		float maxComponent = max3( abs( v ) );
		return length( v / maxComponent ) * maxComponent;
	}
#endif
struct IncidentLight {
	vec3 color;
	vec3 direction;
	bool visible;
};
struct ReflectedLight {
	vec3 directDiffuse;
	vec3 directSpecular;
	vec3 indirectDiffuse;
	vec3 indirectSpecular;
};
#ifdef USE_ALPHAHASH
	varying vec3 vPosition;
#endif
vec3 transformDirection( in vec3 dir, in mat4 matrix ) {
	return normalize( ( matrix * vec4( dir, 0.0 ) ).xyz );
}
#define inverseTransformDirection transformDirectionByInverseViewMatrix
vec3 transformNormalByInverseViewMatrix( in vec3 normal, in mat4 viewMatrix ) {
	return normalize( ( vec4( normal, 0.0 ) * viewMatrix ).xyz );
}
vec3 transformDirectionByInverseViewMatrix( in vec3 dir, in mat4 viewMatrix ) {
	return normalize( ( vec4( dir, 0.0 ) * viewMatrix ).xyz );
}
bool isPerspectiveMatrix( mat4 m ) {
	return m[ 2 ][ 3 ] == - 1.0;
}
vec2 equirectUv( in vec3 dir ) {
	float u = atan( dir.z, dir.x ) * RECIPROCAL_PI2 + 0.5;
	float v = asin( clamp( dir.y, - 1.0, 1.0 ) ) * RECIPROCAL_PI + 0.5;
	return vec2( u, v );
}
vec3 BRDF_Lambert( const in vec3 diffuseColor ) {
	return RECIPROCAL_PI * diffuseColor;
}
vec3 F_Schlick( const in vec3 f0, const in float f90, const in float dotVH ) {
	float fresnel = exp2( ( - 5.55473 * dotVH - 6.98316 ) * dotVH );
	return f0 * ( 1.0 - fresnel ) + ( f90 * fresnel );
}
float F_Schlick( const in float f0, const in float f90, const in float dotVH ) {
	float fresnel = exp2( ( - 5.55473 * dotVH - 6.98316 ) * dotVH );
	return f0 * ( 1.0 - fresnel ) + ( f90 * fresnel );
} // validated`,defaultnormal_vertex:`vec3 transformedNormal = objectNormal;
#ifdef USE_TANGENT
	vec3 transformedTangent = objectTangent;
#endif
#ifdef USE_BATCHING
	mat3 bm = mat3( batchingMatrix );
	transformedNormal /= vec3( dot( bm[ 0 ], bm[ 0 ] ), dot( bm[ 1 ], bm[ 1 ] ), dot( bm[ 2 ], bm[ 2 ] ) );
	transformedNormal = bm * transformedNormal;
	#ifdef USE_TANGENT
		transformedTangent = bm * transformedTangent;
	#endif
#endif
#ifdef USE_INSTANCING
	mat3 im = mat3( instanceMatrix );
	transformedNormal /= vec3( dot( im[ 0 ], im[ 0 ] ), dot( im[ 1 ], im[ 1 ] ), dot( im[ 2 ], im[ 2 ] ) );
	transformedNormal = im * transformedNormal;
	#ifdef USE_TANGENT
		transformedTangent = im * transformedTangent;
	#endif
#endif
transformedNormal = normalMatrix * transformedNormal;
#ifdef FLIP_SIDED
	transformedNormal = - transformedNormal;
#endif
#ifdef USE_TANGENT
	transformedTangent = ( modelViewMatrix * vec4( transformedTangent, 0.0 ) ).xyz;
#endif`,displacementmap_pars_vertex:`#ifdef USE_DISPLACEMENTMAP
	uniform sampler2D displacementMap;
	uniform float displacementScale;
	uniform float displacementBias;
#endif`,displacementmap_vertex:`#ifdef USE_DISPLACEMENTMAP
	transformed += normalize( objectNormal ) * ( texture2D( displacementMap, vDisplacementMapUv ).x * displacementScale + displacementBias );
#endif`,emissivemap_fragment:`#ifdef USE_EMISSIVEMAP
	vec4 emissiveColor = texture2D( emissiveMap, vEmissiveMapUv );
	#ifdef DECODE_VIDEO_TEXTURE_EMISSIVE
		emissiveColor = sRGBTransferEOTF( emissiveColor );
	#endif
	totalEmissiveRadiance *= emissiveColor.rgb;
#endif`,emissivemap_pars_fragment:`#ifdef USE_EMISSIVEMAP
	uniform sampler2D emissiveMap;
#endif`,colorspace_fragment:`gl_FragColor = linearToOutputTexel( gl_FragColor );`,colorspace_pars_fragment:`vec4 LinearTransferOETF( in vec4 value ) {
	return value;
}
vec4 sRGBTransferEOTF( in vec4 value ) {
	return vec4( mix( pow( value.rgb * 0.9478672986 + vec3( 0.0521327014 ), vec3( 2.4 ) ), value.rgb * 0.0773993808, vec3( lessThanEqual( value.rgb, vec3( 0.04045 ) ) ) ), value.a );
}
vec4 sRGBTransferOETF( in vec4 value ) {
	return vec4( mix( pow( value.rgb, vec3( 0.41666 ) ) * 1.055 - vec3( 0.055 ), value.rgb * 12.92, vec3( lessThanEqual( value.rgb, vec3( 0.0031308 ) ) ) ), value.a );
}`,envmap_fragment:`#ifdef USE_ENVMAP
	#ifdef ENV_WORLDPOS
		vec3 cameraToFrag;
		if ( isOrthographic ) {
			cameraToFrag = normalize( vec3( - viewMatrix[ 0 ][ 2 ], - viewMatrix[ 1 ][ 2 ], - viewMatrix[ 2 ][ 2 ] ) );
		} else {
			cameraToFrag = normalize( vWorldPosition - cameraPosition );
		}
		vec3 worldNormal = transformNormalByInverseViewMatrix( normal, viewMatrix );
		#ifdef ENVMAP_MODE_REFLECTION
			vec3 reflectVec = reflect( cameraToFrag, worldNormal );
		#else
			vec3 reflectVec = refract( cameraToFrag, worldNormal, refractionRatio );
		#endif
	#else
		vec3 reflectVec = vReflect;
	#endif
	#ifdef ENVMAP_TYPE_CUBE
		vec4 envColor = textureCube( envMap, envMapRotation * reflectVec );
		#ifdef ENVMAP_BLENDING_MULTIPLY
			outgoingLight = mix( outgoingLight, outgoingLight * envColor.xyz, specularStrength * reflectivity );
		#elif defined( ENVMAP_BLENDING_MIX )
			outgoingLight = mix( outgoingLight, envColor.xyz, specularStrength * reflectivity );
		#elif defined( ENVMAP_BLENDING_ADD )
			outgoingLight += envColor.xyz * specularStrength * reflectivity;
		#endif
	#endif
#endif`,envmap_common_pars_fragment:`#ifdef USE_ENVMAP
	uniform float envMapIntensity;
	uniform mat3 envMapRotation;
	uniform samplerCube envMap;
	#ifdef ENVMAP_TYPE_PMREM
		float roughnessToMip( const in float roughness ) {
			float r = clamp( roughness, 0.0, 1.0 );
			return ENVMAP_MAX_LOD * r * ( 2.0 - r );
		}
	#endif
#endif`,envmap_pars_fragment:`#ifdef USE_ENVMAP
	uniform float reflectivity;
	#if defined( USE_BUMPMAP ) || defined( USE_NORMALMAP ) || defined( PHONG ) || defined( LAMBERT )
		#define ENV_WORLDPOS
	#endif
	#ifdef ENV_WORLDPOS
		varying vec3 vWorldPosition;
		uniform float refractionRatio;
	#else
		varying vec3 vReflect;
	#endif
#endif`,envmap_pars_vertex:`#ifdef USE_ENVMAP
	#if defined( USE_BUMPMAP ) || defined( USE_NORMALMAP ) || defined( PHONG ) || defined( LAMBERT )
		#define ENV_WORLDPOS
	#endif
	#ifdef ENV_WORLDPOS
		
		varying vec3 vWorldPosition;
	#else
		varying vec3 vReflect;
		uniform float refractionRatio;
	#endif
#endif`,envmap_physical_pars_fragment:`#ifdef USE_ANISOTROPY
	vec3 getAnisotropyBentNormal( const in vec3 viewDir, const in vec3 normal, const in float roughness, const in vec3 bitangent, const in float anisotropy ) {
		vec3 bentNormal = cross( bitangent, viewDir );
		bentNormal = normalize( cross( bentNormal, bitangent ) );
		return normalize( mix( bentNormal, normal, pow2( pow2( 1.0 - anisotropy * ( 1.0 - roughness ) ) ) ) );
	}
#endif
#ifdef USE_ENVMAP
	vec3 getIBLIrradiance( const in vec3 normal ) {
		#ifdef ENVMAP_TYPE_PMREM
			vec3 worldNormal = transformNormalByInverseViewMatrix( normal, viewMatrix );
			vec4 envMapColor = textureLod( envMap, envMapRotation * worldNormal, ENVMAP_MAX_LOD );
			return PI * envMapColor.rgb * envMapIntensity;
		#else
			return vec3( 0.0 );
		#endif
	}
	vec3 getIBLRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness ) {
		#ifdef ENVMAP_TYPE_PMREM
			vec3 reflectVec = reflect( - viewDir, normal );
			reflectVec = normalize( mix( reflectVec, normal, pow4( roughness ) ) );
			reflectVec = transformDirectionByInverseViewMatrix( reflectVec, viewMatrix );
			vec4 envMapColor = textureLod( envMap, envMapRotation * reflectVec, roughnessToMip( roughness ) );
			return envMapColor.rgb * envMapIntensity;
		#else
			return vec3( 0.0 );
		#endif
	}
	#ifdef USE_RETROREFLECTION
		vec3 getIBLRetroRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness ) {
			#ifdef ENVMAP_TYPE_PMREM
				vec3 retroVec = normalize( mix( viewDir, normal, pow4( roughness ) ) );
				retroVec = transformDirectionByInverseViewMatrix( retroVec, viewMatrix );
				vec4 envMapColor = textureLod( envMap, envMapRotation * retroVec, roughnessToMip( roughness ) );
				return envMapColor.rgb * envMapIntensity;
			#else
				return vec3( 0.0 );
			#endif
		}
	#endif
	#ifdef USE_ANISOTROPY
		vec3 getIBLAnisotropyRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness, const in vec3 bitangent, const in float anisotropy ) {
			#ifdef ENVMAP_TYPE_PMREM
				return getIBLRadiance( viewDir, getAnisotropyBentNormal( viewDir, normal, roughness, bitangent, anisotropy ), roughness );
			#else
				return vec3( 0.0 );
			#endif
		}
		#ifdef USE_RETROREFLECTION
			vec3 getIBLAnisotropyRetroRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness, const in vec3 bitangent, const in float anisotropy ) {
				#ifdef ENVMAP_TYPE_PMREM
					return getIBLRetroRadiance( viewDir, getAnisotropyBentNormal( viewDir, normal, roughness, bitangent, anisotropy ), roughness );
				#else
					return vec3( 0.0 );
				#endif
			}
		#endif
	#endif
#endif`,envmap_vertex:`#ifdef USE_ENVMAP
	#ifdef ENV_WORLDPOS
		vWorldPosition = worldPosition.xyz;
	#else
		vec3 cameraToVertex;
		if ( isOrthographic ) {
			cameraToVertex = normalize( vec3( - viewMatrix[ 0 ][ 2 ], - viewMatrix[ 1 ][ 2 ], - viewMatrix[ 2 ][ 2 ] ) );
		} else {
			cameraToVertex = normalize( worldPosition.xyz - cameraPosition );
		}
		vec3 worldNormal = transformNormalByInverseViewMatrix( transformedNormal, viewMatrix );
		#ifdef ENVMAP_MODE_REFLECTION
			vReflect = reflect( cameraToVertex, worldNormal );
		#else
			vReflect = refract( cameraToVertex, worldNormal, refractionRatio );
		#endif
	#endif
#endif`,fog_vertex:`#ifdef USE_FOG
	vFogDepth = - mvPosition.z;
#endif`,fog_pars_vertex:`#ifdef USE_FOG
	varying float vFogDepth;
#endif`,fog_fragment:`#ifdef USE_FOG
	#ifdef FOG_EXP2
		float fogFactor = 1.0 - exp( - fogDensity * fogDensity * vFogDepth * vFogDepth );
	#else
		float fogFactor = smoothstep( fogNear, fogFar, vFogDepth );
	#endif
	gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );
#endif`,fog_pars_fragment:`#ifdef USE_FOG
	uniform vec3 fogColor;
	varying float vFogDepth;
	#ifdef FOG_EXP2
		uniform float fogDensity;
	#else
		uniform float fogNear;
		uniform float fogFar;
	#endif
#endif`,gradientmap_pars_fragment:`#ifdef USE_GRADIENTMAP
	uniform sampler2D gradientMap;
#endif
vec3 getGradientIrradiance( vec3 normal, vec3 lightDirection ) {
	float dotNL = dot( normal, lightDirection );
	vec2 coord = vec2( dotNL * 0.5 + 0.5, 0.0 );
	#ifdef USE_GRADIENTMAP
		return vec3( textureLod( gradientMap, coord, 0.0 ).r );
	#else
		vec2 fw = fwidth( coord ) * 0.5;
		return mix( vec3( 0.7 ), vec3( 1.0 ), smoothstep( 0.7 - fw.x, 0.7 + fw.x, coord.x ) );
	#endif
}`,lightmap_pars_fragment:`#ifdef USE_LIGHTMAP
	uniform sampler2D lightMap;
	uniform float lightMapIntensity;
#endif`,lights_lambert_fragment:`LambertMaterial material;
material.diffuseColor = diffuseColor.rgb;
material.specularStrength = specularStrength;`,lights_lambert_pars_fragment:`varying vec3 vViewPosition;
struct LambertMaterial {
	vec3 diffuseColor;
	float specularStrength;
};
void RE_Direct_Lambert( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in LambertMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
void RE_IndirectDiffuse_Lambert( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in LambertMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_Lambert
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Lambert`,lights_pars_begin:`uniform bool receiveShadow;
uniform vec3 ambientLightColor;
vec3 getAmbientLightIrradiance( const in vec3 ambientLightColor ) {
	vec3 irradiance = ambientLightColor;
	return irradiance;
}
float getDistanceAttenuation( const in float lightDistance, const in float cutoffDistance, const in float decayExponent ) {
	float distanceFalloff = 1.0 / max( pow( lightDistance, decayExponent ), 0.01 );
	if ( cutoffDistance > 0.0 ) {
		distanceFalloff *= pow2( saturate( 1.0 - pow4( lightDistance / cutoffDistance ) ) );
	}
	return distanceFalloff;
}
float getSpotAttenuation( const in float coneCosine, const in float penumbraCosine, const in float angleCosine ) {
	return smoothstep( coneCosine, penumbraCosine, angleCosine );
}
#if NUM_SUN_LIGHTS > 0
	struct SunLight {
		vec3 direction;
		vec3 color;
	};
	uniform SunLight sunLights[ NUM_SUN_LIGHTS ];
	void getSunLightInfo( const in SunLight sunLight, out IncidentLight light ) {
		light.color = sunLight.color;
		light.direction = sunLight.direction;
		light.visible = true;
	}
#endif
#if NUM_DIR_LIGHTS > 0
	struct DirectionalLight {
		vec3 direction;
		vec3 color;
	};
	uniform DirectionalLight directionalLights[ NUM_DIR_LIGHTS ];
	void getDirectionalLightInfo( const in DirectionalLight directionalLight, out IncidentLight light ) {
		light.color = directionalLight.color;
		light.direction = directionalLight.direction;
		light.visible = true;
	}
#endif
#if NUM_POINT_LIGHTS > 0
	struct PointLight {
		vec3 position;
		vec3 color;
		float distance;
		float decay;
	};
	uniform PointLight pointLights[ NUM_POINT_LIGHTS ];
	void getPointLightInfo( const in PointLight pointLight, const in vec3 geometryPosition, out IncidentLight light ) {
		vec3 lVector = pointLight.position - geometryPosition;
		light.direction = normalize( lVector );
		float lightDistance = length( lVector );
		light.color = pointLight.color;
		light.color *= getDistanceAttenuation( lightDistance, pointLight.distance, pointLight.decay );
		light.visible = ( light.color != vec3( 0.0 ) );
	}
#endif
#if NUM_SPOT_LIGHTS > 0
	struct SpotLight {
		vec3 position;
		vec3 direction;
		vec3 color;
		float distance;
		float decay;
		float coneCos;
		float penumbraCos;
	};
	uniform SpotLight spotLights[ NUM_SPOT_LIGHTS ];
	void getSpotLightInfo( const in SpotLight spotLight, const in vec3 geometryPosition, out IncidentLight light ) {
		vec3 lVector = spotLight.position - geometryPosition;
		light.direction = normalize( lVector );
		float angleCos = dot( light.direction, spotLight.direction );
		float spotAttenuation = getSpotAttenuation( spotLight.coneCos, spotLight.penumbraCos, angleCos );
		if ( spotAttenuation > 0.0 ) {
			float lightDistance = length( lVector );
			light.color = spotLight.color * spotAttenuation;
			light.color *= getDistanceAttenuation( lightDistance, spotLight.distance, spotLight.decay );
			light.visible = ( light.color != vec3( 0.0 ) );
		} else {
			light.color = vec3( 0.0 );
			light.visible = false;
		}
	}
#endif
#if NUM_RECT_AREA_LIGHTS > 0
	struct RectAreaLight {
		vec3 color;
		vec3 position;
		vec3 halfWidth;
		vec3 halfHeight;
	};
	uniform sampler2D ltc_1;	uniform sampler2D ltc_2;
	uniform RectAreaLight rectAreaLights[ NUM_RECT_AREA_LIGHTS ];
#endif
#if NUM_HEMI_LIGHTS > 0
	struct HemisphereLight {
		vec3 direction;
		vec3 skyColor;
		vec3 groundColor;
	};
	uniform HemisphereLight hemisphereLights[ NUM_HEMI_LIGHTS ];
	vec3 getHemisphereLightIrradiance( const in HemisphereLight hemiLight, const in vec3 normal ) {
		float dotNL = dot( normal, hemiLight.direction );
		float hemiDiffuseWeight = 0.5 * dotNL + 0.5;
		vec3 irradiance = mix( hemiLight.groundColor, hemiLight.skyColor, hemiDiffuseWeight );
		return irradiance;
	}
	vec3 getHemisphereLightRadiance( const in HemisphereLight hemiLight, const in vec3 radianceVec, const in float roughness ) {
		float alpha = pow2( roughness );
		float t = 2.0 * alpha / ( 1.0 + alpha );
		float dotRL = dot( radianceVec, hemiLight.direction );
		float pixelHalfWidth = 0.5 * length( vec2( dFdx( dotRL ), dFdy( dotRL ) ) );
		float lobeWidth2 = pow2( t ) * ( 1.0 - pow2( dotRL ) );
		float upper = sqrt( pow2( dotRL + pixelHalfWidth ) + lobeWidth2 );
		float lower = sqrt( pow2( dotRL - pixelHalfWidth ) + lobeWidth2 );
		float hemiSpecularWeight = saturate( dotRL / max( upper + lower, 2e-4 ) + 0.5 );
		return mix( hemiLight.groundColor, hemiLight.skyColor, hemiSpecularWeight ) * RECIPROCAL_PI;
	}
#endif
vec3 getIndirectLightRadiance( const in vec3 lookupVec, const in vec3 lookupNormal, const in float roughness ) {
	vec3 radiance = getAmbientLightIrradiance( ambientLightColor ) * RECIPROCAL_PI;
	#if ( NUM_HEMI_LIGHTS > 0 )
		vec3 radianceVec = normalize( mix( lookupVec, lookupNormal, pow4( roughness ) ) );
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_HEMI_LIGHTS; i ++ ) {
			radiance += getHemisphereLightRadiance( hemisphereLights[ i ], radianceVec, roughness );
		}
		#pragma unroll_loop_end
	#endif
	return radiance;
}
#include <lightprobes_pars_fragment>`,lights_toon_fragment:`ToonMaterial material;
material.diffuseColor = diffuseColor.rgb;`,lights_toon_pars_fragment:`varying vec3 vViewPosition;
struct ToonMaterial {
	vec3 diffuseColor;
};
void RE_Direct_Toon( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in ToonMaterial material, inout ReflectedLight reflectedLight ) {
	vec3 irradiance = getGradientIrradiance( geometryNormal, directLight.direction ) * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
void RE_IndirectDiffuse_Toon( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in ToonMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_Toon
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Toon`,lights_phong_fragment:`BlinnPhongMaterial material;
material.diffuseColor = diffuseColor.rgb;
material.specularColor = specular;
material.specularShininess = shininess;
material.specularStrength = specularStrength;`,lights_phong_pars_fragment:`varying vec3 vViewPosition;
struct BlinnPhongMaterial {
	vec3 diffuseColor;
	vec3 specularColor;
	float specularShininess;
	float specularStrength;
};
void RE_Direct_BlinnPhong( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in BlinnPhongMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
	reflectedLight.directSpecular += irradiance * BRDF_BlinnPhong( directLight.direction, geometryViewDir, geometryNormal, material.specularColor, material.specularShininess ) * material.specularStrength;
}
void RE_IndirectDiffuse_BlinnPhong( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in BlinnPhongMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_BlinnPhong
#define RE_IndirectDiffuse		RE_IndirectDiffuse_BlinnPhong`,lights_physical_fragment:`PhysicalMaterial material;
material.diffuseColor = diffuseColor.rgb;
material.diffuseContribution = diffuseColor.rgb * ( 1.0 - metalnessFactor );
material.metalness = metalnessFactor;
vec3 dxy = max( abs( dFdx( nonPerturbedNormal ) ), abs( dFdy( nonPerturbedNormal ) ) );
float geometryRoughness = max( max( dxy.x, dxy.y ), dxy.z );
material.roughness = max( roughnessFactor, 0.045 );
material.roughness += geometryRoughness;
material.roughness = min( material.roughness, 1.0 );
#ifdef USE_DIFFUSE_ROUGHNESS
	float diffuseRoughnessFactor = diffuseRoughness;
	#ifdef USE_DIFFUSE_ROUGHNESSMAP
		diffuseRoughnessFactor *= texture2D( diffuseRoughnessMap, vDiffuseRoughnessMapUv ).r;
	#endif
	material.diffuseRoughness = saturate( diffuseRoughnessFactor );
#endif
#ifdef IOR
	material.ior = ior;
	#ifdef USE_SPECULAR
		float specularIntensityFactor = specularIntensity;
		vec3 specularColorFactor = specularColor;
		#ifdef USE_SPECULAR_COLORMAP
			specularColorFactor *= texture2D( specularColorMap, vSpecularColorMapUv ).rgb;
		#endif
		#ifdef USE_SPECULAR_INTENSITYMAP
			specularIntensityFactor *= texture2D( specularIntensityMap, vSpecularIntensityMapUv ).a;
		#endif
		material.specularF90 = mix( specularIntensityFactor, 1.0, metalnessFactor );
	#else
		float specularIntensityFactor = 1.0;
		vec3 specularColorFactor = vec3( 1.0 );
		material.specularF90 = 1.0;
	#endif
	material.specularColor = min( pow2( ( material.ior - 1.0 ) / ( material.ior + 1.0 ) ) * specularColorFactor, vec3( 1.0 ) ) * specularIntensityFactor;
	material.specularColorBlended = mix( material.specularColor, diffuseColor.rgb, metalnessFactor );
#else
	material.specularColor = vec3( 0.04 );
	material.specularColorBlended = mix( material.specularColor, diffuseColor.rgb, metalnessFactor );
	material.specularF90 = 1.0;
#endif
#ifdef USE_CLEARCOAT
	material.clearcoat = clearcoat;
	material.clearcoatRoughness = clearcoatRoughness;
	material.clearcoatF0 = vec3( 0.04 );
	material.clearcoatF90 = 1.0;
	#ifdef USE_CLEARCOATMAP
		material.clearcoat *= texture2D( clearcoatMap, vClearcoatMapUv ).x;
	#endif
	#ifdef USE_CLEARCOAT_ROUGHNESSMAP
		material.clearcoatRoughness *= texture2D( clearcoatRoughnessMap, vClearcoatRoughnessMapUv ).y;
	#endif
	material.clearcoat = saturate( material.clearcoat );	material.clearcoatRoughness = max( material.clearcoatRoughness, 0.045 );
	material.clearcoatRoughness += geometryRoughness;
	material.clearcoatRoughness = min( material.clearcoatRoughness, 1.0 );
#endif
#ifdef USE_DISPERSION
	material.dispersion = dispersion;
#endif
#ifdef USE_RETROREFLECTION
	material.retroreflectivity = retroreflectivity;
#endif
#ifdef USE_IRIDESCENCE
	material.iridescence = iridescence;
	material.iridescenceIOR = iridescenceIOR;
	#ifdef USE_IRIDESCENCEMAP
		material.iridescence *= texture2D( iridescenceMap, vIridescenceMapUv ).r;
	#endif
	#ifdef USE_IRIDESCENCE_THICKNESSMAP
		material.iridescenceThickness = (iridescenceThicknessMaximum - iridescenceThicknessMinimum) * texture2D( iridescenceThicknessMap, vIridescenceThicknessMapUv ).g + iridescenceThicknessMinimum;
	#else
		material.iridescenceThickness = iridescenceThicknessMaximum;
	#endif
#endif
#ifdef USE_SHEEN
	material.sheenColor = sheenColor;
	#ifdef USE_SHEEN_COLORMAP
		material.sheenColor *= texture2D( sheenColorMap, vSheenColorMapUv ).rgb;
	#endif
	material.sheenRoughness = clamp( sheenRoughness, 0.0001, 1.0 );
	#ifdef USE_SHEEN_ROUGHNESSMAP
		material.sheenRoughness *= texture2D( sheenRoughnessMap, vSheenRoughnessMapUv ).a;
	#endif
#endif
#ifdef USE_ANISOTROPY
	#ifdef USE_ANISOTROPYMAP
		mat2 anisotropyMat = mat2( anisotropyVector.x, anisotropyVector.y, - anisotropyVector.y, anisotropyVector.x );
		vec3 anisotropyPolar = texture2D( anisotropyMap, vAnisotropyMapUv ).rgb;
		vec2 anisotropyV = anisotropyMat * normalize( 2.0 * anisotropyPolar.rg - vec2( 1.0 ) ) * anisotropyPolar.b;
	#else
		vec2 anisotropyV = anisotropyVector;
	#endif
	material.anisotropy = length( anisotropyV );
	if( material.anisotropy == 0.0 ) {
		anisotropyV = vec2( 1.0, 0.0 );
	} else {
		anisotropyV /= material.anisotropy;
		material.anisotropy = saturate( material.anisotropy );
	}
	material.alphaT = mix( pow2( material.roughness ), 1.0, pow2( material.anisotropy ) );
	material.anisotropyT = tbn[ 0 ] * anisotropyV.x + tbn[ 1 ] * anisotropyV.y;
	material.anisotropyB = tbn[ 1 ] * anisotropyV.x - tbn[ 0 ] * anisotropyV.y;
#endif`,lights_physical_pars_fragment:`uniform sampler2D dfgLUT;
struct PhysicalMaterial {
	vec3 diffuseColor;
	vec3 diffuseContribution;
	vec3 specularColor;
	vec3 specularColorBlended;
	float roughness;
	float metalness;
	float specularF90;
	float dispersion;
	vec2 dfg;
	vec3 multiScatteringCompensation;
	#ifdef USE_DIFFUSE_ROUGHNESS
		float diffuseRoughness;
	#endif
	#ifdef USE_RETROREFLECTION
		float retroreflectivity;
	#endif
	#ifdef USE_CLEARCOAT
		float clearcoat;
		float clearcoatRoughness;
		vec3 clearcoatF0;
		float clearcoatF90;
	#endif
	#ifdef USE_IRIDESCENCE
		float iridescence;
		float iridescenceIOR;
		float iridescenceThickness;
		vec3 iridescenceFresnel;
		vec3 iridescenceF0Dielectric;
		vec3 iridescenceF0Metallic;
	#endif
	#ifdef USE_SHEEN
		vec3 sheenColor;
		float sheenRoughness;
	#endif
	#ifdef IOR
		float ior;
	#endif
	#ifdef USE_TRANSMISSION
		float transmission;
		float transmissionAlpha;
		float thickness;
		float attenuationDistance;
		vec3 attenuationColor;
	#endif
	#ifdef USE_ANISOTROPY
		float anisotropy;
		float alphaT;
		vec3 anisotropyT;
		vec3 anisotropyB;
	#endif
};
vec3 clearcoatSpecularDirect = vec3( 0.0 );
vec3 clearcoatSpecularIndirect = vec3( 0.0 );
vec3 sheenSpecularDirect = vec3( 0.0 );
vec3 sheenSpecularIndirect = vec3(0.0 );
vec3 Schlick_to_F0( const in vec3 f, const in float f90, const in float dotVH ) {
    float x = clamp( 1.0 - dotVH, 0.0, 1.0 );
    float x2 = x * x;
    float x5 = clamp( x * x2 * x2, 0.0, 0.9999 );
    return ( f - vec3( f90 ) * x5 ) / ( 1.0 - x5 );
}
#ifdef USE_DIFFUSE_ROUGHNESS
	const float EON_EPSILON = 1e-7;
	float FON_DirectionalAlbedo( const in float mu, const in float roughness, const in float A ) {
		float muComp = 1.0 - mu;
		float gOverPi = muComp * ( 0.0571085289 + muComp * ( 0.491881867 + muComp * ( - 0.332181442 + muComp * 0.0714429953 ) ) );
		return A * ( 1.0 + roughness * gOverPi );
	}
	vec3 BRDF_EON( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in vec3 diffuseColor, const in float roughness ) {
		vec3 rho = saturate( diffuseColor );
		if ( roughness <= EON_EPSILON ) return BRDF_Lambert( rho );
		float dotNL = saturate( dot( normal, lightDir ) );
		float dotNV = saturate( dot( normal, viewDir ) );
		float s = dot( lightDir, viewDir ) - dotNL * dotNV;
		float sOverT = ( s > 0.0 ) ? s / max( max( dotNL, dotNV ), EON_EPSILON ) : s;
		float A = 1.0 / ( 1.0 + ( 0.5 - 2.0 / ( 3.0 * PI ) ) * roughness );
		vec3 singleScatter = rho * RECIPROCAL_PI * A * ( 1.0 + roughness * sOverT );
		float averageAlbedo = A * ( 1.0 + ( 2.0 / 3.0 - 28.0 / ( 15.0 * PI ) ) * roughness );
		float albedoV = FON_DirectionalAlbedo( dotNV, roughness, A );
		float albedoL = FON_DirectionalAlbedo( dotNL, roughness, A );
		vec3 rhoMultiScatter = rho * rho * averageAlbedo / max( vec3( EON_EPSILON ), vec3( 1.0 ) - rho * ( 1.0 - averageAlbedo ) );
		vec3 multiScatter = rhoMultiScatter * RECIPROCAL_PI
			* max( EON_EPSILON, 1.0 - albedoV )
			* max( EON_EPSILON, 1.0 - albedoL )
			/ max( EON_EPSILON, 1.0 - averageAlbedo );
		return singleScatter + multiScatter;
	}
	vec3 EON_DirectionalAlbedo( const in vec3 diffuseColor, const in float roughness, const in float dotNV ) {
		vec3 rho = saturate( diffuseColor );
		if ( roughness <= EON_EPSILON ) return rho;
		float A = 1.0 / ( 1.0 + ( 0.5 - 2.0 / ( 3.0 * PI ) ) * roughness );
		float directionalAlbedo = FON_DirectionalAlbedo( dotNV, roughness, A );
		float averageAlbedo = A * ( 1.0 + ( 2.0 / 3.0 - 28.0 / ( 15.0 * PI ) ) * roughness );
		vec3 rhoMultiScatter = rho * rho * averageAlbedo / max( vec3( EON_EPSILON ), vec3( 1.0 ) - rho * ( 1.0 - averageAlbedo ) );
		return rho * directionalAlbedo + rhoMultiScatter * ( 1.0 - directionalAlbedo );
	}
#endif
float V_GGX_SmithCorrelated( const in float alpha, const in float dotNL, const in float dotNV ) {
	float a2 = pow2( alpha );
	float gv = dotNL * sqrt( a2 + ( 1.0 - a2 ) * pow2( dotNV ) );
	float gl = dotNV * sqrt( a2 + ( 1.0 - a2 ) * pow2( dotNL ) );
	return 0.5 / max( gv + gl, EPSILON );
}
float D_GGX( const in float alpha, const in float dotNH ) {
	float a2 = pow2( alpha );
	float denom = pow2( dotNH ) * ( a2 - 1.0 ) + 1.0;
	return RECIPROCAL_PI * a2 / pow2( denom );
}
#ifdef USE_ANISOTROPY
	float V_GGX_SmithCorrelated_Anisotropic( const in float alphaT, const in float alphaB, const in float dotTV, const in float dotBV, const in float dotTL, const in float dotBL, const in float dotNV, const in float dotNL ) {
		float gv = dotNL * length( vec3( alphaT * dotTV, alphaB * dotBV, dotNV ) );
		float gl = dotNV * length( vec3( alphaT * dotTL, alphaB * dotBL, dotNL ) );
		return 0.5 / max( gv + gl, EPSILON );
	}
	float D_GGX_Anisotropic( const in float alphaT, const in float alphaB, const in float dotNH, const in float dotTH, const in float dotBH ) {
		float a2 = alphaT * alphaB;
		highp vec3 v = vec3( alphaB * dotTH, alphaT * dotBH, a2 * dotNH );
		highp float v2 = dot( v, v );
		float w2 = a2 / v2;
		return RECIPROCAL_PI * a2 * pow2 ( w2 );
	}
#endif
#ifdef USE_CLEARCOAT
	vec3 BRDF_GGX_Clearcoat( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in PhysicalMaterial material) {
		vec3 f0 = material.clearcoatF0;
		float f90 = material.clearcoatF90;
		float roughness = max( material.clearcoatRoughness, 0.045 );
		float alpha = pow2( roughness );
		vec3 halfDir = normalize( lightDir + viewDir );
		float dotNL = saturate( dot( normal, lightDir ) );
		float dotNV = saturate( dot( normal, viewDir ) );
		float dotNH = saturate( dot( normal, halfDir ) );
		float dotVH = saturate( dot( viewDir, halfDir ) );
		vec3 F = F_Schlick( f0, f90, dotVH );
		float V = V_GGX_SmithCorrelated( alpha, dotNL, dotNV );
		float D = D_GGX( alpha, dotNH );
		return F * ( V * D );
	}
#endif
vec3 BRDF_GGX( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in PhysicalMaterial material ) {
	vec3 f0 = material.specularColorBlended;
	float f90 = material.specularF90;
	float roughness = max( material.roughness, 0.045 );
	float alpha = pow2( roughness );
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNL = saturate( dot( normal, lightDir ) );
	float dotNV = saturate( dot( normal, viewDir ) );
	float dotNH = saturate( dot( normal, halfDir ) );
	float dotVH = saturate( dot( viewDir, halfDir ) );
	vec3 F = F_Schlick( f0, f90, dotVH );
	#ifdef USE_IRIDESCENCE
		F = mix( F, material.iridescenceFresnel, material.iridescence );
	#endif
	#ifdef USE_ANISOTROPY
		float dotTL = dot( material.anisotropyT, lightDir );
		float dotTV = dot( material.anisotropyT, viewDir );
		float dotTH = dot( material.anisotropyT, halfDir );
		float dotBL = dot( material.anisotropyB, lightDir );
		float dotBV = dot( material.anisotropyB, viewDir );
		float dotBH = dot( material.anisotropyB, halfDir );
		float alphaT = max( material.alphaT, alpha );
		float V = V_GGX_SmithCorrelated_Anisotropic( alphaT, alpha, dotTV, dotBV, dotTL, dotBL, dotNV, dotNL );
		float D = D_GGX_Anisotropic( alphaT, alpha, dotNH, dotTH, dotBH );
	#else
		float V = V_GGX_SmithCorrelated( alpha, dotNL, dotNV );
		float D = D_GGX( alpha, dotNH );
	#endif
	return F * ( V * D );
}
vec2 LTC_Uv( const in vec3 N, const in vec3 V, const in float roughness ) {
	const float LUT_SIZE = 64.0;
	const float LUT_SCALE = ( LUT_SIZE - 1.0 ) / LUT_SIZE;
	const float LUT_BIAS = 0.5 / LUT_SIZE;
	float dotNV = saturate( dot( N, V ) );
	vec2 uv = vec2( roughness, sqrt( 1.0 - dotNV ) );
	uv = uv * LUT_SCALE + LUT_BIAS;
	return uv;
}
float LTC_ClippedSphereFormFactor( const in vec3 f ) {
	float l = length( f );
	return max( ( l * l + f.z ) / ( l + 1.0 ), 0.0 );
}
vec3 LTC_EdgeVectorFormFactor( const in vec3 v1, const in vec3 v2 ) {
	float x = dot( v1, v2 );
	float y = abs( x );
	float a = 0.8543985 + ( 0.4965155 + 0.0145206 * y ) * y;
	float b = 3.4175940 + ( 4.1616724 + y ) * y;
	float v = a / b;
	float theta_sintheta = ( x > 0.0 ) ? v : 0.5 * inversesqrt( max( 1.0 - x * x, 1e-7 ) ) - v;
	return cross( v1, v2 ) * theta_sintheta;
}
vec3 LTC_Evaluate( const in vec3 N, const in vec3 V, const in vec3 P, const in mat3 mInv, const in vec3 rectCoords[ 4 ] ) {
	vec3 v1 = rectCoords[ 1 ] - rectCoords[ 0 ];
	vec3 v2 = rectCoords[ 3 ] - rectCoords[ 0 ];
	vec3 lightNormal = cross( v1, v2 );
	if( dot( lightNormal, P - rectCoords[ 0 ] ) < 0.0 ) return vec3( 0.0 );
	vec3 T1, T2;
	T1 = normalize( V - N * dot( V, N ) );
	T2 = - cross( N, T1 );
	mat3 mat = mInv * transpose( mat3( T1, T2, N ) );
	vec3 coords[ 4 ];
	coords[ 0 ] = mat * ( rectCoords[ 0 ] - P );
	coords[ 1 ] = mat * ( rectCoords[ 1 ] - P );
	coords[ 2 ] = mat * ( rectCoords[ 2 ] - P );
	coords[ 3 ] = mat * ( rectCoords[ 3 ] - P );
	coords[ 0 ] = normalize( coords[ 0 ] );
	coords[ 1 ] = normalize( coords[ 1 ] );
	coords[ 2 ] = normalize( coords[ 2 ] );
	coords[ 3 ] = normalize( coords[ 3 ] );
	vec3 vectorFormFactor = vec3( 0.0 );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 0 ], coords[ 1 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 1 ], coords[ 2 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 2 ], coords[ 3 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 3 ], coords[ 0 ] );
	float result = LTC_ClippedSphereFormFactor( vectorFormFactor );
	return vec3( result );
}
#if defined( USE_SHEEN )
float D_Charlie( float roughness, float dotNH ) {
	float alpha = pow2( roughness );
	float invAlpha = 1.0 / alpha;
	float cos2h = dotNH * dotNH;
	float sin2h = max( 1.0 - cos2h, 0.0078125 );
	return ( 2.0 + invAlpha ) * pow( sin2h, invAlpha * 0.5 ) / ( 2.0 * PI );
}
float V_Neubelt( float dotNV, float dotNL ) {
	return saturate( 1.0 / ( 4.0 * ( dotNL + dotNV - dotNL * dotNV ) ) );
}
vec3 BRDF_Sheen( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, vec3 sheenColor, const in float sheenRoughness ) {
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNL = saturate( dot( normal, lightDir ) );
	float dotNV = saturate( dot( normal, viewDir ) );
	float dotNH = saturate( dot( normal, halfDir ) );
	float D = D_Charlie( sheenRoughness, dotNH );
	float V = V_Neubelt( dotNV, dotNL );
	return sheenColor * ( D * V );
}
#endif
float IBLSheenBRDF( const in vec3 normal, const in vec3 viewDir, const in float roughness ) {
	float dotNV = saturate( dot( normal, viewDir ) );
	float r2 = roughness * roughness;
	float rInv = 1.0 / ( roughness + 0.1 );
	float a = -1.9362 + 1.0678 * roughness + 0.4573 * r2 - 0.8469 * rInv;
	float b = -0.6014 + 0.5538 * roughness - 0.4670 * r2 - 0.1255 * rInv;
	float DG = exp( a * dotNV + b );
	return saturate( DG );
}
vec3 EnvironmentBRDF( const in vec3 normal, const in vec3 viewDir, const in vec3 specularColor, const in float specularF90, const in float roughness ) {
	float dotNV = saturate( dot( normal, viewDir ) );
	vec2 fab = textureLod( dfgLUT, vec2( roughness, dotNV ), 0.0 ).rg;
	return specularColor * fab.x + specularF90 * fab.y;
}
#ifdef USE_IRIDESCENCE
void computeMultiscatteringIridescence( const in vec2 fab, const in vec3 specularColor, const in float specularF90, const in float iridescence, const in vec3 iridescenceF0, inout vec3 singleScatter, inout vec3 multiScatter ) {
#else
void computeMultiscattering( const in vec2 fab, const in vec3 specularColor, const in float specularF90, inout vec3 singleScatter, inout vec3 multiScatter ) {
#endif
	#ifdef USE_IRIDESCENCE
		vec3 Fr = mix( specularColor, iridescenceF0, iridescence );
	#else
		vec3 Fr = specularColor;
	#endif
	vec3 FssEss = Fr * fab.x + specularF90 * fab.y;
	float Ess = fab.x + fab.y;
	float Ems = 1.0 - Ess;
	vec3 Favg = Fr + ( 1.0 - Fr ) * 0.047619;	vec3 Fms = FssEss * Favg / ( 1.0 - Ems * Favg );
	singleScatter += FssEss;
	multiScatter += Fms * Ems;
}
#if NUM_RECT_AREA_LIGHTS > 0
	void RE_Direct_RectArea_Physical( const in RectAreaLight rectAreaLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
		vec3 normal = geometryNormal;
		vec3 viewDir = geometryViewDir;
		vec3 position = geometryPosition;
		vec3 lightPos = rectAreaLight.position;
		vec3 halfWidth = rectAreaLight.halfWidth;
		vec3 halfHeight = rectAreaLight.halfHeight;
		vec3 lightColor = rectAreaLight.color;
		float roughness = material.roughness;
		vec3 rectCoords[ 4 ];
		rectCoords[ 0 ] = lightPos + halfWidth - halfHeight;		rectCoords[ 1 ] = lightPos - halfWidth - halfHeight;
		rectCoords[ 2 ] = lightPos - halfWidth + halfHeight;
		rectCoords[ 3 ] = lightPos + halfWidth + halfHeight;
		vec2 uv = LTC_Uv( normal, viewDir, roughness );
		vec4 t1 = textureLod( ltc_1, uv, 0.0 );
		vec4 t2 = textureLod( ltc_2, uv, 0.0 );
		mat3 mInv = mat3(
			vec3( t1.x, 0, t1.y ),
			vec3(    0, 1,    0 ),
			vec3( t1.z, 0, t1.w )
		);
		vec3 fresnel = ( material.specularColorBlended * t2.x + ( material.specularF90 - material.specularColorBlended ) * t2.y );
		reflectedLight.directSpecular += lightColor * fresnel * LTC_Evaluate( normal, viewDir, position, mInv, rectCoords );
		reflectedLight.directDiffuse += lightColor * material.diffuseContribution * LTC_Evaluate( normal, viewDir, position, mat3( 1.0 ), rectCoords );
		#ifdef USE_CLEARCOAT
			vec3 Ncc = geometryClearcoatNormal;
			vec2 uvClearcoat = LTC_Uv( Ncc, viewDir, material.clearcoatRoughness );
			vec4 t1Clearcoat = textureLod( ltc_1, uvClearcoat, 0.0 );
			vec4 t2Clearcoat = textureLod( ltc_2, uvClearcoat, 0.0 );
			mat3 mInvClearcoat = mat3(
				vec3( t1Clearcoat.x, 0, t1Clearcoat.y ),
				vec3(             0, 1,             0 ),
				vec3( t1Clearcoat.z, 0, t1Clearcoat.w )
			);
			vec3 fresnelClearcoat = material.clearcoatF0 * t2Clearcoat.x + ( material.clearcoatF90 - material.clearcoatF0 ) * t2Clearcoat.y;
			clearcoatSpecularDirect += lightColor * fresnelClearcoat * LTC_Evaluate( Ncc, viewDir, position, mInvClearcoat, rectCoords );
		#endif
	}
#endif
void RE_Direct_Physical( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	#ifdef USE_CLEARCOAT
		float dotNLcc = saturate( dot( geometryClearcoatNormal, directLight.direction ) );
		vec3 ccIrradiance = dotNLcc * directLight.color;
		clearcoatSpecularDirect += ccIrradiance * BRDF_GGX_Clearcoat( directLight.direction, geometryViewDir, geometryClearcoatNormal, material );
	#endif
	#ifdef USE_SHEEN
 
 		sheenSpecularDirect += irradiance * BRDF_Sheen( directLight.direction, geometryViewDir, geometryNormal, material.sheenColor, material.sheenRoughness );
 
 		float sheenAlbedoV = IBLSheenBRDF( geometryNormal, geometryViewDir, material.sheenRoughness );
 		float sheenAlbedoL = IBLSheenBRDF( geometryNormal, directLight.direction, material.sheenRoughness );
 
 		float sheenEnergyComp = 1.0 - max3( material.sheenColor ) * max( sheenAlbedoV, sheenAlbedoL );
 
 		irradiance *= sheenEnergyComp;
 
 	#endif
	vec3 specularBRDF = BRDF_GGX( directLight.direction, geometryViewDir, geometryNormal, material );
	#ifdef USE_RETROREFLECTION
		vec3 retroViewDir = reflect( - geometryViewDir, geometryNormal );
		vec3 retroSpecularBRDF = BRDF_GGX( directLight.direction, retroViewDir, geometryNormal, material );
		specularBRDF = mix( specularBRDF, retroSpecularBRDF, saturate( material.retroreflectivity ) );
	#endif
	reflectedLight.directSpecular += irradiance * specularBRDF * material.multiScatteringCompensation;
	vec3 halfDir = normalize( directLight.direction + geometryViewDir );
	float dotVH = saturate( dot( geometryViewDir, halfDir ) );
	vec3 F = F_Schlick( material.specularColor, material.specularF90, dotVH );
	#ifdef USE_RETROREFLECTION
		vec3 retroHalfDir = normalize( directLight.direction + retroViewDir );
		float dotRetroVH = saturate( dot( retroViewDir, retroHalfDir ) );
		vec3 retroF = F_Schlick( material.specularColor, material.specularF90, dotRetroVH );
		F = mix( F, retroF, saturate( material.retroreflectivity ) );
	#endif
	#ifdef USE_DIFFUSE_ROUGHNESS
		vec3 diffuseBRDF = BRDF_EON( directLight.direction, geometryViewDir, geometryNormal, material.diffuseColor, material.diffuseRoughness ) * ( 1.0 - material.metalness );
	#else
		vec3 diffuseBRDF = BRDF_Lambert( material.diffuseContribution );
	#endif
	reflectedLight.directDiffuse += irradiance * diffuseBRDF * ( 1.0 - F );
}
void RE_IndirectDiffuse_Physical( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
	vec3 singleScattering = vec3( 0.0 );
	vec3 multiScattering = vec3( 0.0 );
	#ifdef USE_IRIDESCENCE
		computeMultiscatteringIridescence( material.dfg, material.specularColor, material.specularF90, material.iridescence, material.iridescenceF0Dielectric, singleScattering, multiScattering );
	#else
		computeMultiscattering( material.dfg, material.specularColor, material.specularF90, singleScattering, multiScattering );
	#endif
	#ifdef USE_DIFFUSE_ROUGHNESS
		float dotNV = saturate( dot( geometryNormal, geometryViewDir ) );
		vec3 diffuseAlbedo = EON_DirectionalAlbedo( material.diffuseColor, material.diffuseRoughness, dotNV ) * ( 1.0 - material.metalness );
		vec3 diffuse = irradiance * RECIPROCAL_PI * diffuseAlbedo * ( 1.0 - singleScattering - multiScattering );
	#else
		vec3 diffuse = irradiance * BRDF_Lambert( material.diffuseContribution ) * ( 1.0 - singleScattering - multiScattering );
	#endif
	#ifdef USE_SHEEN
		float sheenAlbedo = IBLSheenBRDF( geometryNormal, geometryViewDir, material.sheenRoughness );
		sheenSpecularIndirect += irradiance * material.sheenColor * sheenAlbedo * RECIPROCAL_PI;
		float sheenEnergyComp = 1.0 - max3( material.sheenColor ) * sheenAlbedo;
		diffuse *= sheenEnergyComp;
	#endif
	reflectedLight.indirectDiffuse += diffuse;
}
void RE_IndirectSpecular_Physical( const in vec3 radiance, const in vec3 clearcoatRadiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight) {
	#ifdef USE_CLEARCOAT
		clearcoatSpecularIndirect += clearcoatRadiance * EnvironmentBRDF( geometryClearcoatNormal, geometryViewDir, material.clearcoatF0, material.clearcoatF90, material.clearcoatRoughness );
	#endif
	vec3 singleScatteringDielectric = vec3( 0.0 );
	vec3 multiScatteringDielectric = vec3( 0.0 );
	vec3 singleScatteringMetallic = vec3( 0.0 );
	vec3 multiScatteringMetallic = vec3( 0.0 );
	#ifdef USE_IRIDESCENCE
		computeMultiscatteringIridescence( material.dfg, material.specularColor, material.specularF90, material.iridescence, material.iridescenceF0Dielectric, singleScatteringDielectric, multiScatteringDielectric );
		computeMultiscatteringIridescence( material.dfg, material.diffuseColor, material.specularF90, material.iridescence, material.iridescenceF0Metallic, singleScatteringMetallic, multiScatteringMetallic );
	#else
		computeMultiscattering( material.dfg, material.specularColor, material.specularF90, singleScatteringDielectric, multiScatteringDielectric );
		computeMultiscattering( material.dfg, material.diffuseColor, material.specularF90, singleScatteringMetallic, multiScatteringMetallic );
	#endif
	vec3 singleScattering = mix( singleScatteringDielectric, singleScatteringMetallic, material.metalness );
	vec3 multiScattering = mix( multiScatteringDielectric, multiScatteringMetallic, material.metalness );
	vec3 indirectSpecular = radiance * ( singleScattering + multiScattering );
	#ifdef USE_SHEEN
		float sheenAlbedo = IBLSheenBRDF( geometryNormal, geometryViewDir, material.sheenRoughness );
		float sheenEnergyComp = 1.0 - max3( material.sheenColor ) * sheenAlbedo;
		indirectSpecular *= sheenEnergyComp;
	#endif
	reflectedLight.indirectSpecular += indirectSpecular;
}
#define RE_Direct				RE_Direct_Physical
#define RE_Direct_RectArea		RE_Direct_RectArea_Physical
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Physical
#define RE_IndirectSpecular		RE_IndirectSpecular_Physical
float computeSpecularOcclusion( const in float dotNV, const in float ambientOcclusion, const in float roughness ) {
	return saturate( pow( dotNV + ambientOcclusion, exp2( - 16.0 * roughness - 1.0 ) ) - 1.0 + ambientOcclusion );
}
vec3 computeMultiBounceOcclusion( const in float visibility, const in vec3 albedo ) {
	vec3 a = 2.0404 * albedo - 0.3324;
	vec3 b = - 4.7951 * albedo + 0.6417;
	vec3 c = 2.7552 * albedo + 0.6903;
	return max( vec3( visibility ), ( ( visibility * a + b ) * visibility + c ) * visibility );
}`,lights_fragment_begin:`
vec3 geometryPosition = - vViewPosition;
vec3 geometryNormal = normal;
vec3 geometryViewDir = ( isOrthographic ) ? vec3( 0, 0, 1 ) : normalize( vViewPosition );
vec3 geometryClearcoatNormal = vec3( 0.0 );
#ifdef USE_CLEARCOAT
	geometryClearcoatNormal = clearcoatNormal;
#endif
#ifdef USE_IRIDESCENCE
	float dotNVi = saturate( dot( normal, geometryViewDir ) );
	if ( material.iridescenceThickness == 0.0 ) {
		material.iridescence = 0.0;
	} else {
		material.iridescence = saturate( material.iridescence );
	}
	if ( material.iridescence > 0.0 ) {
		vec3 iridescenceFresnelDielectric = evalIridescence( 1.0, material.iridescenceIOR, dotNVi, material.iridescenceThickness, material.specularColor );
		vec3 iridescenceFresnelMetallic = evalIridescence( 1.0, material.iridescenceIOR, dotNVi, material.iridescenceThickness, material.diffuseColor );
		material.iridescenceFresnel = mix( iridescenceFresnelDielectric, iridescenceFresnelMetallic, material.metalness );
		material.iridescenceF0Dielectric = Schlick_to_F0( iridescenceFresnelDielectric, 1.0, dotNVi );
		material.iridescenceF0Metallic = Schlick_to_F0( iridescenceFresnelMetallic, 1.0, dotNVi );
	}
#endif
#ifdef STANDARD
	float dotNVms = saturate( dot( geometryNormal, geometryViewDir ) );
	material.dfg = textureLod( dfgLUT, vec2( material.roughness, dotNVms ), 0.0 ).rg;
	#if ( NUM_SUN_LIGHTS > 0 || NUM_DIR_LIGHTS > 0 || NUM_POINT_LIGHTS > 0 || NUM_SPOT_LIGHTS > 0 )
		float EssMs = material.dfg.x + material.dfg.y;
		material.multiScatteringCompensation = 1.0 + material.specularColorBlended * ( 1.0 / EssMs - 1.0 );
	#endif
#endif
IncidentLight directLight;
#if ( NUM_POINT_LIGHTS > 0 ) && defined( RE_Direct )
	PointLight pointLight;
	#if defined( USE_SHADOWMAP ) && NUM_POINT_LIGHT_SHADOWS > 0
	PointLightShadow pointLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_POINT_LIGHTS; i ++ ) {
		pointLight = pointLights[ i ];
		getPointLightInfo( pointLight, geometryPosition, directLight );
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_POINT_LIGHT_SHADOWS ) && ( defined( SHADOWMAP_TYPE_PCF ) || defined( SHADOWMAP_TYPE_BASIC ) )
		pointLightShadow = pointLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getPointShadow( pointShadowMap[ i ], pointLightShadow.shadowMapSize, pointLightShadow.shadowIntensity, pointLightShadow.shadowBias, pointLightShadow.shadowRadius, vPointShadowCoord[ i ], pointLightShadow.shadowCameraNear, pointLightShadow.shadowCameraFar ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_SPOT_LIGHTS > 0 ) && defined( RE_Direct )
	SpotLight spotLight;
	vec4 spotColor;
	vec3 spotLightCoord;
	bool inSpotLightMap;
	#if defined( USE_SHADOWMAP ) && NUM_SPOT_LIGHT_SHADOWS > 0
	SpotLightShadow spotLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHTS; i ++ ) {
		spotLight = spotLights[ i ];
		getSpotLightInfo( spotLight, geometryPosition, directLight );
		#if ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS )
		#define SPOT_LIGHT_MAP_INDEX UNROLLED_LOOP_INDEX
		#elif ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
		#define SPOT_LIGHT_MAP_INDEX NUM_SPOT_LIGHT_MAPS
		#else
		#define SPOT_LIGHT_MAP_INDEX ( UNROLLED_LOOP_INDEX - NUM_SPOT_LIGHT_SHADOWS + NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS )
		#endif
		#if ( SPOT_LIGHT_MAP_INDEX < NUM_SPOT_LIGHT_MAPS )
			spotLightCoord = vSpotLightCoord[ i ].xyz / vSpotLightCoord[ i ].w;
			inSpotLightMap = all( lessThan( abs( spotLightCoord * 2. - 1. ), vec3( 1.0 ) ) );
			spotColor = texture2D( spotLightMap[ SPOT_LIGHT_MAP_INDEX ], spotLightCoord.xy );
			directLight.color = inSpotLightMap ? directLight.color * spotColor.rgb : directLight.color;
		#endif
		#undef SPOT_LIGHT_MAP_INDEX
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
		spotLightShadow = spotLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( spotShadowMap[ i ], spotLightShadow.shadowMapSize, spotLightShadow.shadowIntensity, spotLightShadow.shadowBias, spotLightShadow.shadowRadius, vSpotLightCoord[ i ] ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_SUN_LIGHTS > 0 ) && defined( RE_Direct )
	SunLight sunLight;
	#if defined( USE_SHADOWMAP ) && NUM_SUN_LIGHT_SHADOWS > 0
	SunLightShadow sunLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SUN_LIGHTS; i ++ ) {
		sunLight = sunLights[ i ];
		getSunLightInfo( sunLight, directLight );
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_SUN_LIGHT_SHADOWS )
		sunLightShadow = sunLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getSunShadow( sunShadowMap[ i ], sunLightShadow, UNROLLED_LOOP_INDEX ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_DIR_LIGHTS > 0 ) && defined( RE_Direct )
	DirectionalLight directionalLight;
	#if defined( USE_SHADOWMAP ) && NUM_DIR_LIGHT_SHADOWS > 0
	DirectionalLightShadow directionalLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_DIR_LIGHTS; i ++ ) {
		directionalLight = directionalLights[ i ];
		getDirectionalLightInfo( directionalLight, directLight );
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_DIR_LIGHT_SHADOWS )
		directionalLightShadow = directionalLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( directionalShadowMap[ i ], directionalLightShadow.shadowMapSize, directionalLightShadow.shadowIntensity, directionalLightShadow.shadowBias, directionalLightShadow.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_RECT_AREA_LIGHTS > 0 ) && defined( RE_Direct_RectArea )
	RectAreaLight rectAreaLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_RECT_AREA_LIGHTS; i ++ ) {
		rectAreaLight = rectAreaLights[ i ];
		RE_Direct_RectArea( rectAreaLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if defined( RE_IndirectDiffuse )
	vec3 irradiance = getAmbientLightIrradiance( ambientLightColor );
	#if ( NUM_HEMI_LIGHTS > 0 )
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_HEMI_LIGHTS; i ++ ) {
			irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );
		}
		#pragma unroll_loop_end
	#endif
	#if NUM_LIGHT_PROBE_GRIDS > 0
		vec3 probeWorldPos = ( ( vec4( geometryPosition, 1.0 ) - viewMatrix[ 3 ] ) * viewMatrix ).xyz;
		vec3 probeWorldNormal = transformNormalByInverseViewMatrix( geometryNormal, viewMatrix );
		int probeGrid = - 1;
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_LIGHT_PROBE_GRIDS; i ++ ) {
			if ( isInsideLightProbeGrid( probeWorldPos, probeWorldNormal, probesMin[ i ], probesMax[ i ], probesResolution[ i ] ) ) probeGrid = UNROLLED_LOOP_INDEX;
		}
		#pragma unroll_loop_end
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_LIGHT_PROBE_GRIDS; i ++ ) {
			if ( probeGrid == UNROLLED_LOOP_INDEX ) irradiance += getLightProbeGridIrradiance( probesSH[ i ], probesMin[ i ], probesMax[ i ], probesResolution[ i ], probeWorldPos, probeWorldNormal ) * probesIntensity[ i ];
		}
		#pragma unroll_loop_end
	#endif
#endif
#if defined( RE_IndirectSpecular )
	#ifdef USE_ANISOTROPY
		vec3 radianceNormal = getAnisotropyBentNormal( geometryViewDir, geometryNormal, material.roughness, material.anisotropyB, material.anisotropy );
	#else
		vec3 radianceNormal = geometryNormal;
	#endif
	vec3 radiance = getIndirectLightRadiance( reflect( - geometryViewDir, radianceNormal ), radianceNormal, material.roughness );
	#ifdef USE_RETROREFLECTION
		radiance = mix( radiance, getIndirectLightRadiance( geometryViewDir, radianceNormal, material.roughness ), saturate( material.retroreflectivity ) );
	#endif
	vec3 clearcoatRadiance = vec3( 0.0 );
	#ifdef USE_CLEARCOAT
		clearcoatRadiance += getIndirectLightRadiance( reflect( - geometryViewDir, geometryClearcoatNormal ), geometryClearcoatNormal, material.clearcoatRoughness );
	#endif
#endif`,lights_fragment_maps:`#if defined( RE_IndirectDiffuse )
	#ifdef USE_LIGHTMAP
		vec4 lightMapTexel = texture2D( lightMap, vLightMapUv );
		vec3 lightMapIrradiance = lightMapTexel.rgb * lightMapIntensity;
		irradiance += lightMapIrradiance;
	#endif
	#if defined( USE_ENVMAP ) && defined( ENVMAP_TYPE_PMREM )
		#if defined( STANDARD ) || defined( LAMBERT ) || defined( PHONG )
			irradiance += getIBLIrradiance( geometryNormal );
		#endif
	#endif
#endif
#if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
	#ifdef USE_ANISOTROPY
		vec3 iblRadiance = getIBLAnisotropyRadiance( geometryViewDir, geometryNormal, material.roughness, material.anisotropyB, material.anisotropy );
	#else
		vec3 iblRadiance = getIBLRadiance( geometryViewDir, geometryNormal, material.roughness );
	#endif
	#ifdef USE_RETROREFLECTION
		#ifdef USE_ANISOTROPY
			vec3 retroIBLRadiance = getIBLAnisotropyRetroRadiance( geometryViewDir, geometryNormal, material.roughness, material.anisotropyB, material.anisotropy );
		#else
			vec3 retroIBLRadiance = getIBLRetroRadiance( geometryViewDir, geometryNormal, material.roughness );
		#endif
		iblRadiance = mix( iblRadiance, retroIBLRadiance, saturate( material.retroreflectivity ) );
	#endif
	radiance += iblRadiance;
	#ifdef USE_CLEARCOAT
		clearcoatRadiance += getIBLRadiance( geometryViewDir, geometryClearcoatNormal, material.clearcoatRoughness );
	#endif
#endif`,lights_fragment_end:`#if defined( RE_IndirectDiffuse )
	RE_IndirectDiffuse( irradiance, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
#endif
#if defined( RE_IndirectSpecular )
	RE_IndirectSpecular( radiance, clearcoatRadiance, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
#endif`,lightprobes_pars_fragment:`#if NUM_LIGHT_PROBE_GRIDS > 0
uniform highp sampler3D probesSH[ NUM_LIGHT_PROBE_GRIDS ];
uniform vec3 probesMin[ NUM_LIGHT_PROBE_GRIDS ];
uniform vec3 probesMax[ NUM_LIGHT_PROBE_GRIDS ];
uniform vec3 probesResolution[ NUM_LIGHT_PROBE_GRIDS ];
uniform float probesIntensity[ NUM_LIGHT_PROBE_GRIDS ];
bool isInsideLightProbeGrid( vec3 worldPos, vec3 worldNormal, vec3 probesMin, vec3 probesMax, vec3 probesResolution ) {
	vec3 spacing = ( probesMax - probesMin ) / probesResolution;
	vec3 samplePos = worldPos + worldNormal * spacing * 0.5 * step( 1.5, probesResolution );
	vec3 margin = spacing * 0.01;
	return all( greaterThanEqual( samplePos, probesMin - margin ) ) && all( lessThanEqual( samplePos, probesMax + margin ) );
}
vec3 getLightProbeGridIrradiance( highp sampler3D probesSH, vec3 probesMin, vec3 probesMax, vec3 probesResolution, vec3 worldPos, vec3 worldNormal ) {
	vec3 res = probesResolution;
	vec3 gridRange = probesMax - probesMin;
	vec3 probeSpacing = gridRange / res;
	vec3 samplePos = worldPos + worldNormal * probeSpacing * 0.5;
	vec3 uvw = clamp( ( samplePos - probesMin ) / gridRange, 0.5 / res, 1.0 - 0.5 / res );
	float nz          = res.z;
	float paddedSlices = nz + 2.0;
	float atlasDepth  = 7.0 * paddedSlices;
	float uvZBase     = uvw.z * nz + 1.0;
	vec4 s0 = textureLod( probesSH, vec3( uvw.xy, ( uvZBase                       ) / atlasDepth ), 0.0 );
	vec4 s1 = textureLod( probesSH, vec3( uvw.xy, ( uvZBase +       paddedSlices   ) / atlasDepth ), 0.0 );
	vec4 s2 = textureLod( probesSH, vec3( uvw.xy, ( uvZBase + 2.0 * paddedSlices   ) / atlasDepth ), 0.0 );
	vec4 s3 = textureLod( probesSH, vec3( uvw.xy, ( uvZBase + 3.0 * paddedSlices   ) / atlasDepth ), 0.0 );
	vec4 s4 = textureLod( probesSH, vec3( uvw.xy, ( uvZBase + 4.0 * paddedSlices   ) / atlasDepth ), 0.0 );
	vec4 s5 = textureLod( probesSH, vec3( uvw.xy, ( uvZBase + 5.0 * paddedSlices   ) / atlasDepth ), 0.0 );
	vec4 s6 = textureLod( probesSH, vec3( uvw.xy, ( uvZBase + 6.0 * paddedSlices   ) / atlasDepth ), 0.0 );
	vec3 c0 = s0.xyz;
	vec3 c1 = vec3( s0.w, s1.xy );
	vec3 c2 = vec3( s1.zw, s2.x );
	vec3 c3 = s2.yzw;
	vec3 c4 = s3.xyz;
	vec3 c5 = vec3( s3.w, s4.xy );
	vec3 c6 = vec3( s4.zw, s5.x );
	vec3 c7 = s5.yzw;
	vec3 c8 = s6.xyz;
	float x = worldNormal.x, y = worldNormal.y, z = worldNormal.z;
	vec3 result = c0 * 0.886227;
	result += c1 * 2.0 * 0.511664 * y;
	result += c2 * 2.0 * 0.511664 * z;
	result += c3 * 2.0 * 0.511664 * x;
	result += c4 * 2.0 * 0.429043 * x * y;
	result += c5 * 2.0 * 0.429043 * y * z;
	result += c6 * ( 0.743125 * z * z - 0.247708 );
	result += c7 * 2.0 * 0.429043 * x * z;
	result += c8 * 0.429043 * ( x * x - y * y );
	return max( result, vec3( 0.0 ) );
}
#endif`,logdepthbuf_fragment:`#if defined( USE_LOGARITHMIC_DEPTH_BUFFER )
	gl_FragDepth = vIsPerspective == 0.0 ? gl_FragCoord.z : log2( vFragDepth ) * logDepthBufFC * 0.5;
#endif`,logdepthbuf_pars_fragment:`#if defined( USE_LOGARITHMIC_DEPTH_BUFFER )
	uniform float logDepthBufFC;
	varying float vFragDepth;
	varying float vIsPerspective;
#endif`,logdepthbuf_pars_vertex:`#ifdef USE_LOGARITHMIC_DEPTH_BUFFER
	varying float vFragDepth;
	varying float vIsPerspective;
#endif`,logdepthbuf_vertex:`#ifdef USE_LOGARITHMIC_DEPTH_BUFFER
	vFragDepth = 1.0 + gl_Position.w;
	vIsPerspective = float( isPerspectiveMatrix( projectionMatrix ) );
#endif`,map_fragment:`#ifdef USE_MAP
	vec4 sampledDiffuseColor = texture2D( map, vMapUv );
	#ifdef DECODE_VIDEO_TEXTURE
		sampledDiffuseColor = sRGBTransferEOTF( sampledDiffuseColor );
	#endif
	diffuseColor *= sampledDiffuseColor;
#endif`,map_pars_fragment:`#ifdef USE_MAP
	uniform sampler2D map;
#endif`,map_particle_fragment:`#if defined( USE_MAP ) || defined( USE_ALPHAMAP )
	#if defined( USE_POINTS_UV )
		vec2 uv = vUv;
	#else
		vec2 uv = ( uvTransform * vec3( gl_PointCoord.x, 1.0 - gl_PointCoord.y, 1 ) ).xy;
	#endif
#endif
#ifdef USE_MAP
	diffuseColor *= texture2D( map, uv );
#endif
#ifdef USE_ALPHAMAP
	diffuseColor.a *= texture2D( alphaMap, uv ).g;
#endif`,map_particle_pars_fragment:`#if defined( USE_POINTS_UV )
	varying vec2 vUv;
#else
	#if defined( USE_MAP ) || defined( USE_ALPHAMAP )
		uniform mat3 uvTransform;
	#endif
#endif
#ifdef USE_MAP
	uniform sampler2D map;
#endif
#ifdef USE_ALPHAMAP
	uniform sampler2D alphaMap;
#endif`,metalnessmap_fragment:`float metalnessFactor = metalness;
#ifdef USE_METALNESSMAP
	vec4 texelMetalness = texture2D( metalnessMap, vMetalnessMapUv );
	metalnessFactor *= texelMetalness.b;
#endif`,metalnessmap_pars_fragment:`#ifdef USE_METALNESSMAP
	uniform sampler2D metalnessMap;
#endif`,morphinstance_vertex:`#ifdef USE_INSTANCING_MORPH
	float morphTargetInfluences[ MORPHTARGETS_COUNT ];
	float morphTargetBaseInfluence = texelFetch( morphTexture, ivec2( 0, gl_InstanceID ), 0 ).r;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		morphTargetInfluences[i] =  texelFetch( morphTexture, ivec2( i + 1, gl_InstanceID ), 0 ).r;
	}
#endif`,morphcolor_vertex:`#if defined( USE_MORPHCOLORS )
	#if defined( USE_COLOR_ALPHA )
		vColor *= morphTargetBaseInfluence;
	#elif defined( USE_COLOR )
		vColor.rgb *= morphTargetBaseInfluence;
	#endif
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		#if defined( USE_COLOR_ALPHA )
			if ( morphTargetInfluences[ i ] != 0.0 ) vColor += getMorph( gl_VertexID, i, 2 ) * morphTargetInfluences[ i ];
		#elif defined( USE_COLOR )
			if ( morphTargetInfluences[ i ] != 0.0 ) vColor.rgb += getMorph( gl_VertexID, i, 2 ).rgb * morphTargetInfluences[ i ];
		#endif
	}
#endif`,morphnormal_vertex:`#ifdef USE_MORPHNORMALS
	objectNormal *= morphTargetBaseInfluence;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		if ( morphTargetInfluences[ i ] != 0.0 ) objectNormal += getMorph( gl_VertexID, i, 1 ).xyz * morphTargetInfluences[ i ];
	}
#endif`,morphtarget_pars_vertex:`#ifdef USE_MORPHTARGETS
	#ifndef USE_INSTANCING_MORPH
		uniform float morphTargetBaseInfluence;
		uniform float morphTargetInfluences[ MORPHTARGETS_COUNT ];
	#endif
	uniform sampler2DArray morphTargetsTexture;
	uniform ivec2 morphTargetsTextureSize;
	vec4 getMorph( const in int vertexIndex, const in int morphTargetIndex, const in int offset ) {
		int texelIndex = vertexIndex * MORPHTARGETS_TEXTURE_STRIDE + offset;
		int y = texelIndex / morphTargetsTextureSize.x;
		int x = texelIndex - y * morphTargetsTextureSize.x;
		ivec3 morphUV = ivec3( x, y, morphTargetIndex );
		return texelFetch( morphTargetsTexture, morphUV, 0 );
	}
#endif`,morphtarget_vertex:`#ifdef USE_MORPHTARGETS
	transformed *= morphTargetBaseInfluence;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		if ( morphTargetInfluences[ i ] != 0.0 ) transformed += getMorph( gl_VertexID, i, 0 ).xyz * morphTargetInfluences[ i ];
	}
#endif`,normal_fragment_begin:`float faceDirection = gl_FrontFacing ? 1.0 : - 1.0;
#ifdef FLAT_SHADED
	vec3 fdx = dFdx( vViewPosition );
	vec3 fdy = dFdy( vViewPosition );
	vec3 normal = normalize( cross( fdx, fdy ) );
#else
	vec3 normal = normalize( vNormal );
	#ifdef DOUBLE_SIDED
		normal *= faceDirection;
	#endif
#endif
#if defined( USE_NORMALMAP_TANGENTSPACE ) || defined( USE_CLEARCOAT_NORMALMAP ) || defined( USE_ANISOTROPY )
	#ifdef USE_TANGENT
		mat3 tbn = mat3( normalize( vTangent ), normalize( vBitangent ), normal );
	#else
		mat3 tbn = getTangentFrame( - vViewPosition, normal,
		#if defined( USE_NORMALMAP )
			vNormalMapUv
		#elif defined( USE_CLEARCOAT_NORMALMAP )
			vClearcoatNormalMapUv
		#else
			vUv
		#endif
		);
	#endif
	#ifdef DOUBLE_SIDED
		tbn[0] *= faceDirection;
		tbn[1] *= faceDirection;
	#endif
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	#ifdef USE_TANGENT
		mat3 tbn2 = mat3( normalize( vTangent ), normalize( vBitangent ), normal );
	#else
		mat3 tbn2 = getTangentFrame( - vViewPosition, normal, vClearcoatNormalMapUv );
	#endif
	#ifdef DOUBLE_SIDED
		tbn2[0] *= faceDirection;
		tbn2[1] *= faceDirection;
	#endif
#endif
vec3 nonPerturbedNormal = normal;`,normal_fragment_maps:`#ifdef USE_NORMALMAP_OBJECTSPACE
	normal = texture2D( normalMap, vNormalMapUv ).xyz * 2.0 - 1.0;
	#ifdef FLIP_SIDED
		normal = - normal;
	#endif
	#ifdef DOUBLE_SIDED
		normal = normal * faceDirection;
	#endif
	normal = normalize( normalMatrix * normal );
#elif defined( USE_NORMALMAP_TANGENTSPACE )
	vec3 mapN = texture2D( normalMap, vNormalMapUv ).xyz * 2.0 - 1.0;
	#if defined( USE_PACKED_NORMALMAP )
		mapN = vec3( mapN.xy, sqrt( saturate( 1.0 - dot( mapN.xy, mapN.xy ) ) ) );
	#endif
	mapN.xy *= normalScale;
	normal = normalize( tbn * mapN );
#elif defined( USE_BUMPMAP )
	normal = perturbNormalArb( - vViewPosition, normal, dHdxy_fwd(), faceDirection );
#endif`,normal_pars_fragment:`#ifndef FLAT_SHADED
	varying vec3 vNormal;
	#ifdef USE_TANGENT
		varying vec3 vTangent;
		varying vec3 vBitangent;
	#endif
#endif`,normal_pars_vertex:`#ifndef FLAT_SHADED
	varying vec3 vNormal;
	#ifdef USE_TANGENT
		varying vec3 vTangent;
		varying vec3 vBitangent;
	#endif
#endif`,normal_vertex:`#ifndef FLAT_SHADED
	vNormal = normalize( transformedNormal );
	#ifdef USE_TANGENT
		vTangent = normalize( transformedTangent );
		vBitangent = normalize( cross( vNormal, vTangent ) * tangent.w );
		#ifdef FLIP_SIDED
			vBitangent = - vBitangent;
		#endif
	#endif
#endif`,normalmap_pars_fragment:`#ifdef USE_NORMALMAP
	uniform sampler2D normalMap;
	uniform vec2 normalScale;
#endif
#ifdef USE_NORMALMAP_OBJECTSPACE
	uniform mat3 normalMatrix;
#endif
#if ! defined ( USE_TANGENT ) && ( defined ( USE_NORMALMAP_TANGENTSPACE ) || defined ( USE_CLEARCOAT_NORMALMAP ) || defined( USE_ANISOTROPY ) )
	mat3 getTangentFrame( vec3 eye_pos, vec3 surf_norm, vec2 uv ) {
		vec3 q0 = dFdx( eye_pos.xyz );
		vec3 q1 = dFdy( eye_pos.xyz );
		vec2 st0 = dFdx( uv.st );
		vec2 st1 = dFdy( uv.st );
		vec3 N = surf_norm;
		vec3 q1perp = cross( q1, N );
		vec3 q0perp = cross( N, q0 );
		vec3 T = q1perp * st0.x + q0perp * st1.x;
		vec3 B = q1perp * st0.y + q0perp * st1.y;
		float det = max( dot( T, T ), dot( B, B ) );
		float scale = ( det == 0.0 ) ? 0.0 : inversesqrt( det );
		return mat3( T * scale, B * scale, N );
	}
#endif`,clearcoat_normal_fragment_begin:`#ifdef USE_CLEARCOAT
	vec3 clearcoatNormal = nonPerturbedNormal;
#endif`,clearcoat_normal_fragment_maps:`#ifdef USE_CLEARCOAT_NORMALMAP
	vec3 clearcoatMapN = texture2D( clearcoatNormalMap, vClearcoatNormalMapUv ).xyz * 2.0 - 1.0;
	clearcoatMapN.xy *= clearcoatNormalScale;
	clearcoatNormal = normalize( tbn2 * clearcoatMapN );
#endif`,clearcoat_pars_fragment:`#ifdef USE_CLEARCOATMAP
	uniform sampler2D clearcoatMap;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	uniform sampler2D clearcoatNormalMap;
	uniform vec2 clearcoatNormalScale;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	uniform sampler2D clearcoatRoughnessMap;
#endif`,iridescence_pars_fragment:`#ifdef USE_IRIDESCENCEMAP
	uniform sampler2D iridescenceMap;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	uniform sampler2D iridescenceThicknessMap;
#endif`,opaque_fragment:`#ifdef OPAQUE
diffuseColor.a = 1.0;
#endif
#ifdef USE_TRANSMISSION
diffuseColor.a *= material.transmissionAlpha;
#endif
gl_FragColor = vec4( outgoingLight, diffuseColor.a );`,packing:`vec3 packNormalToRGB( const in vec3 normal ) {
	return normalize( normal ) * 0.5 + 0.5;
}
vec3 unpackRGBToNormal( const in vec3 rgb ) {
	return 2.0 * rgb.xyz - 1.0;
}
const float PackUpscale = 256. / 255.;const float UnpackDownscale = 255. / 256.;const float ShiftRight8 = 1. / 256.;
const float Inv255 = 1. / 255.;
const vec4 PackFactors = vec4( 1.0, 256.0, 256.0 * 256.0, 256.0 * 256.0 * 256.0 );
const vec2 UnpackFactors2 = vec2( UnpackDownscale, 1.0 / PackFactors.g );
const vec3 UnpackFactors3 = vec3( UnpackDownscale / PackFactors.rg, 1.0 / PackFactors.b );
const vec4 UnpackFactors4 = vec4( UnpackDownscale / PackFactors.rgb, 1.0 / PackFactors.a );
vec4 packDepthToRGBA( const in float v ) {
	if( v <= 0.0 )
		return vec4( 0., 0., 0., 0. );
	if( v >= 1.0 )
		return vec4( 1., 1., 1., 1. );
	float vuf;
	float af = modf( v * PackFactors.a, vuf );
	float bf = modf( vuf * ShiftRight8, vuf );
	float gf = modf( vuf * ShiftRight8, vuf );
	return vec4( vuf * Inv255, gf * PackUpscale, bf * PackUpscale, af );
}
vec3 packDepthToRGB( const in float v ) {
	if( v <= 0.0 )
		return vec3( 0., 0., 0. );
	if( v >= 1.0 )
		return vec3( 1., 1., 1. );
	float vuf;
	float bf = modf( v * PackFactors.b, vuf );
	float gf = modf( vuf * ShiftRight8, vuf );
	return vec3( vuf * Inv255, gf * PackUpscale, bf );
}
vec2 packDepthToRG( const in float v ) {
	if( v <= 0.0 )
		return vec2( 0., 0. );
	if( v >= 1.0 )
		return vec2( 1., 1. );
	float vuf;
	float gf = modf( v * 256., vuf );
	return vec2( vuf * Inv255, gf );
}
float unpackRGBAToDepth( const in vec4 v ) {
	return dot( v, UnpackFactors4 );
}
float unpackRGBToDepth( const in vec3 v ) {
	return dot( v, UnpackFactors3 );
}
float unpackRGToDepth( const in vec2 v ) {
	return v.r * UnpackFactors2.r + v.g * UnpackFactors2.g;
}
vec4 pack2HalfToRGBA( const in vec2 v ) {
	vec4 r = vec4( v.x, fract( v.x * 255.0 ), v.y, fract( v.y * 255.0 ) );
	return vec4( r.x - r.y / 255.0, r.y, r.z - r.w / 255.0, r.w );
}
vec2 unpackRGBATo2Half( const in vec4 v ) {
	return vec2( v.x + ( v.y / 255.0 ), v.z + ( v.w / 255.0 ) );
}
float viewZToOrthographicDepth( const in float viewZ, const in float near, const in float far ) {
	return ( viewZ + near ) / ( near - far );
}
float orthographicDepthToViewZ( const in float depth, const in float near, const in float far ) {
	#ifdef USE_REVERSED_DEPTH_BUFFER
	
		return depth * ( far - near ) - far;
	#else
		return depth * ( near - far ) - near;
	#endif
}
float viewZToPerspectiveDepth( const in float viewZ, const in float near, const in float far ) {
	return ( ( near + viewZ ) * far ) / ( ( far - near ) * viewZ );
}
float perspectiveDepthToViewZ( const in float depth, const in float near, const in float far ) {
	
	#ifdef USE_REVERSED_DEPTH_BUFFER
		return ( near * far ) / ( ( near - far ) * depth - near );
	#else
		return ( near * far ) / ( ( far - near ) * depth - far );
	#endif
}`,premultiplied_alpha_fragment:`#ifdef PREMULTIPLIED_ALPHA
	gl_FragColor.rgb *= gl_FragColor.a;
#endif`,project_vertex:`vec4 mvPosition = vec4( transformed, 1.0 );
#ifdef USE_BATCHING
	mvPosition = batchingMatrix * mvPosition;
#endif
#ifdef USE_INSTANCING
	mvPosition = instanceMatrix * mvPosition;
#endif
mvPosition = modelViewMatrix * mvPosition;
gl_Position = projectionMatrix * mvPosition;`,dithering_fragment:`#ifdef DITHERING
	gl_FragColor.rgb = dithering( gl_FragColor.rgb );
#endif`,dithering_pars_fragment:`#ifdef DITHERING
	vec3 dithering( vec3 color ) {
		float grid_position = rand( gl_FragCoord.xy );
		vec3 dither_shift_RGB = vec3( 0.25 / 255.0, -0.25 / 255.0, 0.25 / 255.0 );
		dither_shift_RGB = mix( 2.0 * dither_shift_RGB, -2.0 * dither_shift_RGB, grid_position );
		return color + dither_shift_RGB;
	}
#endif`,roughnessmap_fragment:`float roughnessFactor = roughness;
#ifdef USE_ROUGHNESSMAP
	vec4 texelRoughness = texture2D( roughnessMap, vRoughnessMapUv );
	roughnessFactor *= texelRoughness.g;
#endif`,roughnessmap_pars_fragment:`#ifdef USE_ROUGHNESSMAP
	uniform sampler2D roughnessMap;
#endif`,shadowmap_pars_fragment:`#if NUM_SPOT_LIGHT_COORDS > 0
	varying vec4 vSpotLightCoord[ NUM_SPOT_LIGHT_COORDS ];
#endif
#if NUM_SPOT_LIGHT_MAPS > 0
	uniform sampler2D spotLightMap[ NUM_SPOT_LIGHT_MAPS ];
#endif
#ifdef USE_SHADOWMAP
	#if NUM_SUN_LIGHT_SHADOWS > 0
		#define SUN_LIGHT_CASCADES 2
		#if defined( SHADOWMAP_TYPE_PCF )
			uniform sampler2DShadow sunShadowMap[ NUM_SUN_LIGHT_SHADOWS ];
		#else
			uniform sampler2D sunShadowMap[ NUM_SUN_LIGHT_SHADOWS ];
		#endif
		uniform mat4 sunShadowMatrix[ NUM_SUN_LIGHT_SHADOWS * SUN_LIGHT_CASCADES ];
		uniform vec4 sunShadowCascade[ NUM_SUN_LIGHT_SHADOWS * SUN_LIGHT_CASCADES ];
		varying vec4 vSunShadowWorldPosition;
		varying vec3 vSunShadowWorldNormal;
		struct SunLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform SunLightShadow sunLightShadows[ NUM_SUN_LIGHT_SHADOWS ];
	#endif
	#if NUM_DIR_LIGHT_SHADOWS > 0
		#if defined( SHADOWMAP_TYPE_PCF )
			uniform sampler2DShadow directionalShadowMap[ NUM_DIR_LIGHT_SHADOWS ];
		#else
			uniform sampler2D directionalShadowMap[ NUM_DIR_LIGHT_SHADOWS ];
		#endif
		varying vec4 vDirectionalShadowCoord[ NUM_DIR_LIGHT_SHADOWS ];
		struct DirectionalLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform DirectionalLightShadow directionalLightShadows[ NUM_DIR_LIGHT_SHADOWS ];
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
		#if defined( SHADOWMAP_TYPE_PCF )
			uniform sampler2DShadow spotShadowMap[ NUM_SPOT_LIGHT_SHADOWS ];
		#else
			uniform sampler2D spotShadowMap[ NUM_SPOT_LIGHT_SHADOWS ];
		#endif
		struct SpotLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform SpotLightShadow spotLightShadows[ NUM_SPOT_LIGHT_SHADOWS ];
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		#if defined( SHADOWMAP_TYPE_PCF )
			uniform samplerCubeShadow pointShadowMap[ NUM_POINT_LIGHT_SHADOWS ];
		#elif defined( SHADOWMAP_TYPE_BASIC )
			uniform samplerCube pointShadowMap[ NUM_POINT_LIGHT_SHADOWS ];
		#endif
		varying vec4 vPointShadowCoord[ NUM_POINT_LIGHT_SHADOWS ];
		struct PointLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
			float shadowCameraNear;
			float shadowCameraFar;
		};
		uniform PointLightShadow pointLightShadows[ NUM_POINT_LIGHT_SHADOWS ];
	#endif
	#if defined( SHADOWMAP_TYPE_PCF )
		float interleavedGradientNoise( vec2 position ) {
			return fract( 52.9829189 * fract( dot( position, vec2( 0.06711056, 0.00583715 ) ) ) );
		}
		vec2 vogelDiskSample( int sampleIndex, int samplesCount, float phi ) {
			const float goldenAngle = 2.399963229728653;
			float r = sqrt( ( float( sampleIndex ) + 0.5 ) / float( samplesCount ) );
			float theta = float( sampleIndex ) * goldenAngle + phi;
			return vec2( cos( theta ), sin( theta ) ) * r;
		}
	#endif
	#if defined( SHADOWMAP_TYPE_PCF )
		float getShadow( sampler2DShadow shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord ) {
			float shadow = 1.0;
			shadowCoord.xyz /= shadowCoord.w;
			#ifdef USE_REVERSED_DEPTH_BUFFER
				shadowCoord.z -= shadowBias;
			#else
				shadowCoord.z += shadowBias;
			#endif
			bool inFrustum = shadowCoord.x >= 0.0 && shadowCoord.x <= 1.0 && shadowCoord.y >= 0.0 && shadowCoord.y <= 1.0;
			bool frustumTest = inFrustum && shadowCoord.z <= 1.0;
			if ( frustumTest ) {
				vec2 texelSize = vec2( 1.0 ) / shadowMapSize;
				vec2 radius = shadowRadius * texelSize;
				float phi = interleavedGradientNoise( gl_FragCoord.xy ) * PI2;
				shadow = (
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 0, 5, phi ) * radius, shadowCoord.z ) ) +
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 1, 5, phi ) * radius, shadowCoord.z ) ) +
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 2, 5, phi ) * radius, shadowCoord.z ) ) +
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 3, 5, phi ) * radius, shadowCoord.z ) ) +
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 4, 5, phi ) * radius, shadowCoord.z ) )
				) * 0.2;
			}
			return mix( 1.0, shadow, shadowIntensity );
		}
	#elif defined( SHADOWMAP_TYPE_VSM )
		float getShadow( sampler2D shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord ) {
			float shadow = 1.0;
			shadowCoord.xyz /= shadowCoord.w;
			#ifdef USE_REVERSED_DEPTH_BUFFER
				shadowCoord.z -= shadowBias;
			#else
				shadowCoord.z += shadowBias;
			#endif
			bool inFrustum = shadowCoord.x >= 0.0 && shadowCoord.x <= 1.0 && shadowCoord.y >= 0.0 && shadowCoord.y <= 1.0;
			bool frustumTest = inFrustum && shadowCoord.z <= 1.0;
			if ( frustumTest ) {
				vec2 distribution = textureLod( shadowMap, shadowCoord.xy, 0.0 ).rg;
				float mean = distribution.x;
				float variance = distribution.y * distribution.y;
				#ifdef USE_REVERSED_DEPTH_BUFFER
					float hard_shadow = step( mean, shadowCoord.z );
				#else
					float hard_shadow = step( shadowCoord.z, mean );
				#endif
				
				if ( hard_shadow == 1.0 ) {
					shadow = 1.0;
				} else {
					variance = max( variance, 0.0000001 );
					float d = shadowCoord.z - mean;
					float p_max = variance / ( variance + d * d );
					p_max = clamp( ( p_max - 0.3 ) / 0.65, 0.0, 1.0 );
					shadow = max( hard_shadow, p_max );
				}
			}
			return mix( 1.0, shadow, shadowIntensity );
		}
	#else
		float getShadow( sampler2D shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord ) {
			float shadow = 1.0;
			shadowCoord.xyz /= shadowCoord.w;
			#ifdef USE_REVERSED_DEPTH_BUFFER
				shadowCoord.z -= shadowBias;
			#else
				shadowCoord.z += shadowBias;
			#endif
			bool inFrustum = shadowCoord.x >= 0.0 && shadowCoord.x <= 1.0 && shadowCoord.y >= 0.0 && shadowCoord.y <= 1.0;
			bool frustumTest = inFrustum && shadowCoord.z <= 1.0;
			if ( frustumTest ) {
				float depth = textureLod( shadowMap, shadowCoord.xy, 0.0 ).r;
				#ifdef USE_REVERSED_DEPTH_BUFFER
					shadow = step( depth, shadowCoord.z );
				#else
					shadow = step( shadowCoord.z, depth );
				#endif
			}
			return mix( 1.0, shadow, shadowIntensity );
		}
	#endif
	#if NUM_SUN_LIGHT_SHADOWS > 0
		float getSunShadow(
			#if defined( SHADOWMAP_TYPE_PCF )
				sampler2DShadow shadowMap,
			#else
				sampler2D shadowMap,
			#endif
			SunLightShadow sunLightShadow,
			int shadowIndex
		) {
			vec4 shadowWorldPosition = vec4( vSunShadowWorldPosition.xyz + vSunShadowWorldNormal * sunLightShadow.shadowNormalBias, 1.0 );
			float viewDepth = vSunShadowWorldPosition.w;
			int cascadeOffset = shadowIndex * SUN_LIGHT_CASCADES;
			float shadow = 1.0;
			for ( int i = SUN_LIGHT_CASCADES - 1; i >= 0; i -- ) {
				vec4 cascade = sunShadowCascade[ cascadeOffset + i ];
				if ( viewDepth >= cascade.x && viewDepth < cascade.y ) {
					float cascadeShadow = getShadow(
						shadowMap,
						sunLightShadow.shadowMapSize,
						sunLightShadow.shadowIntensity,
						sunLightShadow.shadowBias,
						sunLightShadow.shadowRadius,
						sunShadowMatrix[ cascadeOffset + i ] * shadowWorldPosition
					);
					shadow = mix( cascadeShadow, shadow, smoothstep( cascade.z, cascade.y, viewDepth ) );
				}
			}
			return shadow;
		}
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
	#if defined( SHADOWMAP_TYPE_PCF )
	float getPointShadow( samplerCubeShadow shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord, float shadowCameraNear, float shadowCameraFar ) {
		float shadow = 1.0;
		vec3 lightToPosition = shadowCoord.xyz;
		vec3 bd3D = normalize( lightToPosition );
		vec3 absVec = abs( lightToPosition );
		float viewSpaceZ = max( max( absVec.x, absVec.y ), absVec.z );
		if ( viewSpaceZ - shadowCameraFar <= 0.0 && viewSpaceZ - shadowCameraNear >= 0.0 ) {
			float lightDistance = length( lightToPosition );
			float depthRange = shadowCameraFar - shadowCameraNear;
			#ifdef USE_REVERSED_DEPTH_BUFFER
				float depthA = - shadowCameraNear / depthRange - shadowBias;
				float depthB = shadowCameraNear * shadowCameraFar / ( depthRange * lightDistance );
			#else
				float depthA = shadowCameraFar / depthRange + shadowBias;
				float depthB = - shadowCameraNear * shadowCameraFar / ( depthRange * lightDistance );
			#endif
			float texelSize = shadowRadius / shadowMapSize.x;
			vec3 absDir = abs( bd3D );
			vec3 tangent = absDir.x > absDir.z ? vec3( 0.0, 1.0, 0.0 ) : vec3( 1.0, 0.0, 0.0 );
			tangent = normalize( cross( bd3D, tangent ) );
			vec3 bitangent = cross( bd3D, tangent );
			float phi = interleavedGradientNoise( gl_FragCoord.xy ) * PI2;
			shadow = 0.0;
			for ( int i = 0; i < 5; i ++ ) {
				vec2 offset = vogelDiskSample( i, 5, phi );
				vec3 direction = bd3D + ( tangent * offset.x + bitangent * offset.y ) * texelSize;
				vec3 absDirection = abs( direction );
				float dp = depthA + depthB / max( max( absDirection.x, absDirection.y ), absDirection.z );
				shadow += texture( shadowMap, vec4( direction, dp ) );
			}
			shadow *= 0.2;
		}
		return mix( 1.0, shadow, shadowIntensity );
	}
	#elif defined( SHADOWMAP_TYPE_BASIC )
	float getPointShadow( samplerCube shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord, float shadowCameraNear, float shadowCameraFar ) {
		float shadow = 1.0;
		vec3 lightToPosition = shadowCoord.xyz;
		vec3 absVec = abs( lightToPosition );
		float viewSpaceZ = max( max( absVec.x, absVec.y ), absVec.z );
		if ( viewSpaceZ - shadowCameraFar <= 0.0 && viewSpaceZ - shadowCameraNear >= 0.0 ) {
			float dp = ( shadowCameraFar * ( viewSpaceZ - shadowCameraNear ) ) / ( viewSpaceZ * ( shadowCameraFar - shadowCameraNear ) );
			dp += shadowBias;
			vec3 bd3D = normalize( lightToPosition );
			float depth = textureLod( shadowMap, bd3D, 0.0 ).r;
			#ifdef USE_REVERSED_DEPTH_BUFFER
				depth = 1.0 - depth;
			#endif
			shadow = step( dp, depth );
		}
		return mix( 1.0, shadow, shadowIntensity );
	}
	#endif
	#endif
#endif`,shadowmap_pars_vertex:`#if NUM_SPOT_LIGHT_COORDS > 0
	uniform mat4 spotLightMatrix[ NUM_SPOT_LIGHT_COORDS ];
	varying vec4 vSpotLightCoord[ NUM_SPOT_LIGHT_COORDS ];
#endif
#ifdef USE_SHADOWMAP
	#if NUM_SUN_LIGHT_SHADOWS > 0
		varying vec4 vSunShadowWorldPosition;
		varying vec3 vSunShadowWorldNormal;
	#endif
	#if NUM_DIR_LIGHT_SHADOWS > 0
		uniform mat4 directionalShadowMatrix[ NUM_DIR_LIGHT_SHADOWS ];
		varying vec4 vDirectionalShadowCoord[ NUM_DIR_LIGHT_SHADOWS ];
		struct DirectionalLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform DirectionalLightShadow directionalLightShadows[ NUM_DIR_LIGHT_SHADOWS ];
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
		struct SpotLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform SpotLightShadow spotLightShadows[ NUM_SPOT_LIGHT_SHADOWS ];
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		uniform mat4 pointShadowMatrix[ NUM_POINT_LIGHT_SHADOWS ];
		varying vec4 vPointShadowCoord[ NUM_POINT_LIGHT_SHADOWS ];
		struct PointLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
			float shadowCameraNear;
			float shadowCameraFar;
		};
		uniform PointLightShadow pointLightShadows[ NUM_POINT_LIGHT_SHADOWS ];
	#endif
#endif`,shadowmap_vertex:`#if ( defined( USE_SHADOWMAP ) && ( NUM_DIR_LIGHT_SHADOWS > 0 || NUM_SUN_LIGHT_SHADOWS > 0 || NUM_POINT_LIGHT_SHADOWS > 0 ) ) || ( NUM_SPOT_LIGHT_COORDS > 0 )
	#ifdef HAS_NORMAL
		vec3 shadowWorldNormal = transformNormalByInverseViewMatrix( transformedNormal, viewMatrix );
	#else
		vec3 shadowWorldNormal = vec3( 0.0 );
	#endif
	vec4 shadowWorldPosition;
#endif
#if defined( USE_SHADOWMAP )
	#if NUM_SUN_LIGHT_SHADOWS > 0
		vSunShadowWorldPosition = vec4( worldPosition.xyz, - mvPosition.z );
		vSunShadowWorldNormal = shadowWorldNormal;
	#endif
	#if NUM_DIR_LIGHT_SHADOWS > 0
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_DIR_LIGHT_SHADOWS; i ++ ) {
			shadowWorldPosition = worldPosition + vec4( shadowWorldNormal * directionalLightShadows[ i ].shadowNormalBias, 0 );
			vDirectionalShadowCoord[ i ] = directionalShadowMatrix[ i ] * shadowWorldPosition;
		}
		#pragma unroll_loop_end
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_POINT_LIGHT_SHADOWS; i ++ ) {
			shadowWorldPosition = worldPosition + vec4( shadowWorldNormal * pointLightShadows[ i ].shadowNormalBias, 0 );
			vPointShadowCoord[ i ] = pointShadowMatrix[ i ] * shadowWorldPosition;
		}
		#pragma unroll_loop_end
	#endif
#endif
#if NUM_SPOT_LIGHT_COORDS > 0
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHT_COORDS; i ++ ) {
		shadowWorldPosition = worldPosition;
		#if ( defined( USE_SHADOWMAP ) && UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
			shadowWorldPosition.xyz += shadowWorldNormal * spotLightShadows[ i ].shadowNormalBias;
		#endif
		vSpotLightCoord[ i ] = spotLightMatrix[ i ] * shadowWorldPosition;
	}
	#pragma unroll_loop_end
#endif`,shadowmask_pars_fragment:`float getShadowMask() {
	float shadow = 1.0;
	#ifdef USE_SHADOWMAP
	#if NUM_SUN_LIGHT_SHADOWS > 0
	SunLightShadow sunLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SUN_LIGHT_SHADOWS; i ++ ) {
		sunLight = sunLightShadows[ i ];
		shadow *= receiveShadow ? getSunShadow( sunShadowMap[ i ], sunLight, UNROLLED_LOOP_INDEX ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#if NUM_DIR_LIGHT_SHADOWS > 0
	DirectionalLightShadow directionalLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_DIR_LIGHT_SHADOWS; i ++ ) {
		directionalLight = directionalLightShadows[ i ];
		shadow *= receiveShadow ? getShadow( directionalShadowMap[ i ], directionalLight.shadowMapSize, directionalLight.shadowIntensity, directionalLight.shadowBias, directionalLight.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
	SpotLightShadow spotLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHT_SHADOWS; i ++ ) {
		spotLight = spotLightShadows[ i ];
		shadow *= receiveShadow ? getShadow( spotShadowMap[ i ], spotLight.shadowMapSize, spotLight.shadowIntensity, spotLight.shadowBias, spotLight.shadowRadius, vSpotLightCoord[ i ] ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0 && ( defined( SHADOWMAP_TYPE_PCF ) || defined( SHADOWMAP_TYPE_BASIC ) )
	PointLightShadow pointLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_POINT_LIGHT_SHADOWS; i ++ ) {
		pointLight = pointLightShadows[ i ];
		shadow *= receiveShadow ? getPointShadow( pointShadowMap[ i ], pointLight.shadowMapSize, pointLight.shadowIntensity, pointLight.shadowBias, pointLight.shadowRadius, vPointShadowCoord[ i ], pointLight.shadowCameraNear, pointLight.shadowCameraFar ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#endif
	return shadow;
}`,skinbase_vertex:`#ifdef USE_SKINNING
	mat4 boneMatX = getBoneMatrix( skinIndex.x );
	mat4 boneMatY = getBoneMatrix( skinIndex.y );
	mat4 boneMatZ = getBoneMatrix( skinIndex.z );
	mat4 boneMatW = getBoneMatrix( skinIndex.w );
#endif`,skinning_pars_vertex:`#ifdef USE_SKINNING
	uniform mat4 bindMatrix;
	uniform mat4 bindMatrixInverse;
	uniform highp sampler2D boneTexture;
	mat4 getBoneMatrix( const in float i ) {
		int size = textureSize( boneTexture, 0 ).x;
		int j = int( i ) * 4;
		int x = j % size;
		int y = j / size;
		vec4 v1 = texelFetch( boneTexture, ivec2( x, y ), 0 );
		vec4 v2 = texelFetch( boneTexture, ivec2( x + 1, y ), 0 );
		vec4 v3 = texelFetch( boneTexture, ivec2( x + 2, y ), 0 );
		vec4 v4 = texelFetch( boneTexture, ivec2( x + 3, y ), 0 );
		return mat4( v1, v2, v3, v4 );
	}
#endif`,skinning_vertex:`#ifdef USE_SKINNING
	vec4 skinVertex = bindMatrix * vec4( transformed, 1.0 );
	vec4 skinned = vec4( 0.0 );
	skinned += boneMatX * skinVertex * skinWeight.x;
	skinned += boneMatY * skinVertex * skinWeight.y;
	skinned += boneMatZ * skinVertex * skinWeight.z;
	skinned += boneMatW * skinVertex * skinWeight.w;
	transformed = ( bindMatrixInverse * skinned ).xyz;
#endif`,skinnormal_vertex:`#ifdef USE_SKINNING
	mat4 skinMatrix = mat4( 0.0 );
	skinMatrix += skinWeight.x * boneMatX;
	skinMatrix += skinWeight.y * boneMatY;
	skinMatrix += skinWeight.z * boneMatZ;
	skinMatrix += skinWeight.w * boneMatW;
	skinMatrix = bindMatrixInverse * skinMatrix * bindMatrix;
	objectNormal = vec4( skinMatrix * vec4( objectNormal, 0.0 ) ).xyz;
	#ifdef USE_TANGENT
		objectTangent = vec4( skinMatrix * vec4( objectTangent, 0.0 ) ).xyz;
	#endif
#endif`,specularmap_fragment:`float specularStrength;
#ifdef USE_SPECULARMAP
	vec4 texelSpecular = texture2D( specularMap, vSpecularMapUv );
	specularStrength = texelSpecular.r;
#else
	specularStrength = 1.0;
#endif`,specularmap_pars_fragment:`#ifdef USE_SPECULARMAP
	uniform sampler2D specularMap;
#endif`,tonemapping_fragment:`#if defined( TONE_MAPPING )
	gl_FragColor.rgb = toneMapping( gl_FragColor.rgb );
#endif`,tonemapping_pars_fragment:`#ifndef saturate
#define saturate( a ) clamp( a, 0.0, 1.0 )
#endif
uniform float toneMappingExposure;
vec3 LinearToneMapping( vec3 color ) {
	return saturate( toneMappingExposure * color );
}
vec3 ReinhardToneMapping( vec3 color ) {
	color *= toneMappingExposure;
	return saturate( color / ( vec3( 1.0 ) + color ) );
}
vec3 CineonToneMapping( vec3 color ) {
	color *= toneMappingExposure;
	color = max( vec3( 0.0 ), color - 0.004 );
	return pow( ( color * ( 6.2 * color + 0.5 ) ) / ( color * ( 6.2 * color + 1.7 ) + 0.06 ), vec3( 2.2 ) );
}
vec3 RRTAndODTFit( vec3 v ) {
	vec3 a = v * ( v + 0.0245786 ) - 0.000090537;
	vec3 b = v * ( 0.983729 * v + 0.4329510 ) + 0.238081;
	return a / b;
}
vec3 ACESFilmicToneMapping( vec3 color ) {
	const mat3 ACESInputMat = mat3(
		vec3( 0.59719, 0.07600, 0.02840 ),		vec3( 0.35458, 0.90834, 0.13383 ),
		vec3( 0.04823, 0.01566, 0.83777 )
	);
	const mat3 ACESOutputMat = mat3(
		vec3(  1.60475, -0.10208, -0.00327 ),		vec3( -0.53108,  1.10813, -0.07276 ),
		vec3( -0.07367, -0.00605,  1.07602 )
	);
	color *= toneMappingExposure / 0.6;
	color = ACESInputMat * color;
	color = RRTAndODTFit( color );
	color = ACESOutputMat * color;
	return saturate( color );
}
const mat3 LINEAR_REC2020_TO_LINEAR_SRGB = mat3(
	vec3( 1.6605, - 0.1246, - 0.0182 ),
	vec3( - 0.5876, 1.1329, - 0.1006 ),
	vec3( - 0.0728, - 0.0083, 1.1187 )
);
const mat3 LINEAR_SRGB_TO_LINEAR_REC2020 = mat3(
	vec3( 0.6274, 0.0691, 0.0164 ),
	vec3( 0.3293, 0.9195, 0.0880 ),
	vec3( 0.0433, 0.0113, 0.8956 )
);
vec3 agxDefaultContrastApprox( vec3 x ) {
	vec3 x2 = x * x;
	vec3 x4 = x2 * x2;
	return + 15.5 * x4 * x2
		- 40.14 * x4 * x
		+ 31.96 * x4
		- 6.868 * x2 * x
		+ 0.4298 * x2
		+ 0.1191 * x
		- 0.00232;
}
vec3 AgXToneMapping( vec3 color ) {
	const mat3 AgXInsetMatrix = mat3(
		vec3( 0.856627153315983, 0.137318972929847, 0.11189821299995 ),
		vec3( 0.0951212405381588, 0.761241990602591, 0.0767994186031903 ),
		vec3( 0.0482516061458583, 0.101439036467562, 0.811302368396859 )
	);
	const mat3 AgXOutsetMatrix = mat3(
		vec3( 1.1271005818144368, - 0.1413297634984383, - 0.14132976349843826 ),
		vec3( - 0.11060664309660323, 1.157823702216272, - 0.11060664309660294 ),
		vec3( - 0.016493938717834573, - 0.016493938717834257, 1.2519364065950405 )
	);
	const float AgxMinEv = - 12.47393;	const float AgxMaxEv = 4.026069;
	color *= toneMappingExposure;
	color = LINEAR_SRGB_TO_LINEAR_REC2020 * color;
	color = AgXInsetMatrix * color;
	color = max( color, 1e-10 );	color = log2( color );
	color = ( color - AgxMinEv ) / ( AgxMaxEv - AgxMinEv );
	color = clamp( color, 0.0, 1.0 );
	color = agxDefaultContrastApprox( color );
	color = AgXOutsetMatrix * color;
	color = pow( max( vec3( 0.0 ), color ), vec3( 2.2 ) );
	color = LINEAR_REC2020_TO_LINEAR_SRGB * color;
	color = clamp( color, 0.0, 1.0 );
	return color;
}
vec3 NeutralToneMapping( vec3 color ) {
	const float StartCompression = 0.8 - 0.04;
	const float Desaturation = 0.15;
	color *= toneMappingExposure;
	float x = min( color.r, min( color.g, color.b ) );
	float offset = x < 0.08 ? x - 6.25 * x * x : 0.04;
	color -= offset;
	float peak = max( color.r, max( color.g, color.b ) );
	if ( peak < StartCompression ) return color;
	float d = 1. - StartCompression;
	float newPeak = 1. - d * d / ( peak + d - StartCompression );
	color *= newPeak / peak;
	float g = 1. - 1. / ( Desaturation * ( peak - newPeak ) + 1. );
	return mix( color, vec3( newPeak ), g );
}
vec3 CustomToneMapping( vec3 color ) { return color; }`,transmission_fragment:`#ifdef USE_TRANSMISSION
	material.transmission = transmission;
	material.transmissionAlpha = 1.0;
	material.thickness = thickness;
	material.attenuationDistance = attenuationDistance;
	material.attenuationColor = attenuationColor;
	#ifdef USE_TRANSMISSIONMAP
		material.transmission *= texture2D( transmissionMap, vTransmissionMapUv ).r;
	#endif
	#ifdef USE_THICKNESSMAP
		material.thickness *= texture2D( thicknessMap, vThicknessMapUv ).g;
	#endif
	vec3 pos = vWorldPosition;
	vec3 v = normalize( cameraPosition - pos );
	vec3 n = transformNormalByInverseViewMatrix( normal, viewMatrix );
	vec4 transmitted = getIBLVolumeRefraction(
		n, v, material.roughness, material.diffuseContribution, material.specularColorBlended, material.specularF90,
		pos, modelMatrix, viewMatrix, projectionMatrix, material.dispersion, material.ior, material.thickness,
		material.attenuationColor, material.attenuationDistance );
	material.transmissionAlpha = mix( material.transmissionAlpha, transmitted.a, material.transmission );
	totalDiffuse = mix( totalDiffuse, transmitted.rgb, material.transmission );
#endif`,transmission_pars_fragment:`#ifdef USE_TRANSMISSION
	uniform float transmission;
	uniform float thickness;
	uniform float attenuationDistance;
	uniform vec3 attenuationColor;
	#ifdef USE_TRANSMISSIONMAP
		uniform sampler2D transmissionMap;
	#endif
	#ifdef USE_THICKNESSMAP
		uniform sampler2D thicknessMap;
	#endif
	uniform vec2 transmissionSamplerSize;
	uniform sampler2D transmissionSamplerMap;
	uniform mat4 modelMatrix;
	uniform mat4 projectionMatrix;
	varying vec3 vWorldPosition;
	float w0( float a ) {
		return ( 1.0 / 6.0 ) * ( a * ( a * ( - a + 3.0 ) - 3.0 ) + 1.0 );
	}
	float w1( float a ) {
		return ( 1.0 / 6.0 ) * ( a *  a * ( 3.0 * a - 6.0 ) + 4.0 );
	}
	float w2( float a ){
		return ( 1.0 / 6.0 ) * ( a * ( a * ( - 3.0 * a + 3.0 ) + 3.0 ) + 1.0 );
	}
	float w3( float a ) {
		return ( 1.0 / 6.0 ) * ( a * a * a );
	}
	float g0( float a ) {
		return w0( a ) + w1( a );
	}
	float g1( float a ) {
		return w2( a ) + w3( a );
	}
	float h0( float a ) {
		return - 1.0 + w1( a ) / ( w0( a ) + w1( a ) );
	}
	float h1( float a ) {
		return 1.0 + w3( a ) / ( w2( a ) + w3( a ) );
	}
	vec4 bicubic( sampler2D tex, vec2 uv, vec4 texelSize, float lod ) {
		uv = uv * texelSize.zw + 0.5;
		vec2 iuv = floor( uv );
		vec2 fuv = fract( uv );
		float g0x = g0( fuv.x );
		float g1x = g1( fuv.x );
		float h0x = h0( fuv.x );
		float h1x = h1( fuv.x );
		float h0y = h0( fuv.y );
		float h1y = h1( fuv.y );
		vec2 p0 = ( vec2( iuv.x + h0x, iuv.y + h0y ) - 0.5 ) * texelSize.xy;
		vec2 p1 = ( vec2( iuv.x + h1x, iuv.y + h0y ) - 0.5 ) * texelSize.xy;
		vec2 p2 = ( vec2( iuv.x + h0x, iuv.y + h1y ) - 0.5 ) * texelSize.xy;
		vec2 p3 = ( vec2( iuv.x + h1x, iuv.y + h1y ) - 0.5 ) * texelSize.xy;
		return g0( fuv.y ) * ( g0x * textureLod( tex, p0, lod ) + g1x * textureLod( tex, p1, lod ) ) +
			g1( fuv.y ) * ( g0x * textureLod( tex, p2, lod ) + g1x * textureLod( tex, p3, lod ) );
	}
	vec4 textureBicubic( sampler2D sampler, vec2 uv, float lod ) {
		vec2 fLodSize = vec2( textureSize( sampler, int( lod ) ) );
		vec2 cLodSize = vec2( textureSize( sampler, int( lod + 1.0 ) ) );
		vec2 fLodSizeInv = 1.0 / fLodSize;
		vec2 cLodSizeInv = 1.0 / cLodSize;
		vec4 fSample = bicubic( sampler, uv, vec4( fLodSizeInv, fLodSize ), floor( lod ) );
		vec4 cSample = bicubic( sampler, uv, vec4( cLodSizeInv, cLodSize ), ceil( lod ) );
		return mix( fSample, cSample, fract( lod ) );
	}
	vec3 getVolumeTransmissionRay( const in vec3 n, const in vec3 v, const in float thickness, const in float ior, const in mat4 modelMatrix ) {
		vec3 refractionVector = refract( - v, normalize( n ), 1.0 / ior );
		vec3 modelScale;
		modelScale.x = length( vec3( modelMatrix[ 0 ].xyz ) );
		modelScale.y = length( vec3( modelMatrix[ 1 ].xyz ) );
		modelScale.z = length( vec3( modelMatrix[ 2 ].xyz ) );
		return normalize( refractionVector ) * thickness * modelScale;
	}
	float applyIorToRoughness( const in float roughness, const in float ior ) {
		return roughness * clamp( ior * 2.0 - 2.0, 0.0, 1.0 );
	}
	vec4 getTransmissionSample( const in vec2 fragCoord, const in float roughness, const in float ior ) {
		float lod = log2( transmissionSamplerSize.x ) * applyIorToRoughness( roughness, ior );
		return textureBicubic( transmissionSamplerMap, fragCoord.xy, lod );
	}
	vec3 volumeAttenuation( const in float transmissionDistance, const in vec3 attenuationColor, const in float attenuationDistance ) {
		if ( isinf( attenuationDistance ) ) {
			return vec3( 1.0 );
		} else {
			vec3 attenuationCoefficient = -log( attenuationColor ) / attenuationDistance;
			vec3 transmittance = exp( - attenuationCoefficient * transmissionDistance );			return transmittance;
		}
	}
	vec4 getIBLVolumeRefraction( const in vec3 n, const in vec3 v, const in float roughness, const in vec3 diffuseColor,
		const in vec3 specularColor, const in float specularF90, const in vec3 position, const in mat4 modelMatrix,
		const in mat4 viewMatrix, const in mat4 projMatrix, const in float dispersion, const in float ior, const in float thickness,
		const in vec3 attenuationColor, const in float attenuationDistance ) {
		vec4 transmittedLight;
		vec3 transmittance;
		#ifdef USE_DISPERSION
			float halfSpread = ( ior - 1.0 ) * 0.025 * dispersion;
			vec3 iors = vec3( ior - halfSpread, ior, ior + halfSpread );
			for ( int i = 0; i < 3; i ++ ) {
				vec3 transmissionRay = getVolumeTransmissionRay( n, v, thickness, iors[ i ], modelMatrix );
				vec3 refractedRayExit = position + transmissionRay;
				vec4 ndcPos = projMatrix * viewMatrix * vec4( refractedRayExit, 1.0 );
				vec2 refractionCoords = ndcPos.xy / ndcPos.w;
				refractionCoords += 1.0;
				refractionCoords /= 2.0;
				vec4 transmissionSample = getTransmissionSample( refractionCoords, roughness, iors[ i ] );
				transmittedLight[ i ] = transmissionSample[ i ];
				transmittedLight.a += transmissionSample.a;
				transmittance[ i ] = diffuseColor[ i ] * volumeAttenuation( length( transmissionRay ), attenuationColor, attenuationDistance )[ i ];
			}
			transmittedLight.a /= 3.0;
		#else
			vec3 transmissionRay = getVolumeTransmissionRay( n, v, thickness, ior, modelMatrix );
			vec3 refractedRayExit = position + transmissionRay;
			vec4 ndcPos = projMatrix * viewMatrix * vec4( refractedRayExit, 1.0 );
			vec2 refractionCoords = ndcPos.xy / ndcPos.w;
			refractionCoords += 1.0;
			refractionCoords /= 2.0;
			transmittedLight = getTransmissionSample( refractionCoords, roughness, ior );
			transmittance = diffuseColor * volumeAttenuation( length( transmissionRay ), attenuationColor, attenuationDistance );
		#endif
		vec3 attenuatedColor = transmittance * transmittedLight.rgb;
		vec3 F = EnvironmentBRDF( n, v, specularColor, specularF90, roughness );
		float transmittanceFactor = ( transmittance.r + transmittance.g + transmittance.b ) / 3.0;
		return vec4( ( 1.0 - F ) * attenuatedColor, 1.0 - ( 1.0 - transmittedLight.a ) * transmittanceFactor );
	}
#endif`,uv_pars_fragment:`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	varying vec2 vUv;
#endif
#ifdef USE_MAP
	varying vec2 vMapUv;
#endif
#ifdef USE_ALPHAMAP
	varying vec2 vAlphaMapUv;
#endif
#ifdef USE_LIGHTMAP
	varying vec2 vLightMapUv;
#endif
#ifdef USE_AOMAP
	varying vec2 vAoMapUv;
#endif
#ifdef USE_BUMPMAP
	varying vec2 vBumpMapUv;
#endif
#ifdef USE_NORMALMAP
	varying vec2 vNormalMapUv;
#endif
#ifdef USE_EMISSIVEMAP
	varying vec2 vEmissiveMapUv;
#endif
#ifdef USE_METALNESSMAP
	varying vec2 vMetalnessMapUv;
#endif
#ifdef USE_ROUGHNESSMAP
	varying vec2 vRoughnessMapUv;
#endif
#ifdef USE_DIFFUSE_ROUGHNESSMAP
	varying vec2 vDiffuseRoughnessMapUv;
#endif
#ifdef USE_ANISOTROPYMAP
	varying vec2 vAnisotropyMapUv;
#endif
#ifdef USE_CLEARCOATMAP
	varying vec2 vClearcoatMapUv;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	varying vec2 vClearcoatNormalMapUv;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	varying vec2 vClearcoatRoughnessMapUv;
#endif
#ifdef USE_IRIDESCENCEMAP
	varying vec2 vIridescenceMapUv;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	varying vec2 vIridescenceThicknessMapUv;
#endif
#ifdef USE_SHEEN_COLORMAP
	varying vec2 vSheenColorMapUv;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	varying vec2 vSheenRoughnessMapUv;
#endif
#ifdef USE_SPECULARMAP
	varying vec2 vSpecularMapUv;
#endif
#ifdef USE_SPECULAR_COLORMAP
	varying vec2 vSpecularColorMapUv;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	varying vec2 vSpecularIntensityMapUv;
#endif
#ifdef USE_TRANSMISSIONMAP
	uniform mat3 transmissionMapTransform;
	varying vec2 vTransmissionMapUv;
#endif
#ifdef USE_THICKNESSMAP
	uniform mat3 thicknessMapTransform;
	varying vec2 vThicknessMapUv;
#endif`,uv_pars_vertex:`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	varying vec2 vUv;
#endif
#ifdef USE_MAP
	uniform mat3 mapTransform;
	varying vec2 vMapUv;
#endif
#ifdef USE_ALPHAMAP
	uniform mat3 alphaMapTransform;
	varying vec2 vAlphaMapUv;
#endif
#ifdef USE_LIGHTMAP
	uniform mat3 lightMapTransform;
	varying vec2 vLightMapUv;
#endif
#ifdef USE_AOMAP
	uniform mat3 aoMapTransform;
	varying vec2 vAoMapUv;
#endif
#ifdef USE_BUMPMAP
	uniform mat3 bumpMapTransform;
	varying vec2 vBumpMapUv;
#endif
#ifdef USE_NORMALMAP
	uniform mat3 normalMapTransform;
	varying vec2 vNormalMapUv;
#endif
#ifdef USE_DISPLACEMENTMAP
	uniform mat3 displacementMapTransform;
	varying vec2 vDisplacementMapUv;
#endif
#ifdef USE_EMISSIVEMAP
	uniform mat3 emissiveMapTransform;
	varying vec2 vEmissiveMapUv;
#endif
#ifdef USE_METALNESSMAP
	uniform mat3 metalnessMapTransform;
	varying vec2 vMetalnessMapUv;
#endif
#ifdef USE_ROUGHNESSMAP
	uniform mat3 roughnessMapTransform;
	varying vec2 vRoughnessMapUv;
#endif
#ifdef USE_DIFFUSE_ROUGHNESSMAP
	uniform mat3 diffuseRoughnessMapTransform;
	varying vec2 vDiffuseRoughnessMapUv;
#endif
#ifdef USE_ANISOTROPYMAP
	uniform mat3 anisotropyMapTransform;
	varying vec2 vAnisotropyMapUv;
#endif
#ifdef USE_CLEARCOATMAP
	uniform mat3 clearcoatMapTransform;
	varying vec2 vClearcoatMapUv;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	uniform mat3 clearcoatNormalMapTransform;
	varying vec2 vClearcoatNormalMapUv;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	uniform mat3 clearcoatRoughnessMapTransform;
	varying vec2 vClearcoatRoughnessMapUv;
#endif
#ifdef USE_SHEEN_COLORMAP
	uniform mat3 sheenColorMapTransform;
	varying vec2 vSheenColorMapUv;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	uniform mat3 sheenRoughnessMapTransform;
	varying vec2 vSheenRoughnessMapUv;
#endif
#ifdef USE_IRIDESCENCEMAP
	uniform mat3 iridescenceMapTransform;
	varying vec2 vIridescenceMapUv;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	uniform mat3 iridescenceThicknessMapTransform;
	varying vec2 vIridescenceThicknessMapUv;
#endif
#ifdef USE_SPECULARMAP
	uniform mat3 specularMapTransform;
	varying vec2 vSpecularMapUv;
#endif
#ifdef USE_SPECULAR_COLORMAP
	uniform mat3 specularColorMapTransform;
	varying vec2 vSpecularColorMapUv;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	uniform mat3 specularIntensityMapTransform;
	varying vec2 vSpecularIntensityMapUv;
#endif
#ifdef USE_TRANSMISSIONMAP
	uniform mat3 transmissionMapTransform;
	varying vec2 vTransmissionMapUv;
#endif
#ifdef USE_THICKNESSMAP
	uniform mat3 thicknessMapTransform;
	varying vec2 vThicknessMapUv;
#endif`,uv_vertex:`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	vUv = vec3( uv, 1 ).xy;
#endif
#ifdef USE_MAP
	vMapUv = ( mapTransform * vec3( MAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ALPHAMAP
	vAlphaMapUv = ( alphaMapTransform * vec3( ALPHAMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_LIGHTMAP
	vLightMapUv = ( lightMapTransform * vec3( LIGHTMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_AOMAP
	vAoMapUv = ( aoMapTransform * vec3( AOMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_BUMPMAP
	vBumpMapUv = ( bumpMapTransform * vec3( BUMPMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_NORMALMAP
	vNormalMapUv = ( normalMapTransform * vec3( NORMALMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_DISPLACEMENTMAP
	vDisplacementMapUv = ( displacementMapTransform * vec3( DISPLACEMENTMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_EMISSIVEMAP
	vEmissiveMapUv = ( emissiveMapTransform * vec3( EMISSIVEMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_METALNESSMAP
	vMetalnessMapUv = ( metalnessMapTransform * vec3( METALNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ROUGHNESSMAP
	vRoughnessMapUv = ( roughnessMapTransform * vec3( ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_DIFFUSE_ROUGHNESSMAP
	vDiffuseRoughnessMapUv = ( diffuseRoughnessMapTransform * vec3( DIFFUSE_ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ANISOTROPYMAP
	vAnisotropyMapUv = ( anisotropyMapTransform * vec3( ANISOTROPYMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOATMAP
	vClearcoatMapUv = ( clearcoatMapTransform * vec3( CLEARCOATMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	vClearcoatNormalMapUv = ( clearcoatNormalMapTransform * vec3( CLEARCOAT_NORMALMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	vClearcoatRoughnessMapUv = ( clearcoatRoughnessMapTransform * vec3( CLEARCOAT_ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_IRIDESCENCEMAP
	vIridescenceMapUv = ( iridescenceMapTransform * vec3( IRIDESCENCEMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	vIridescenceThicknessMapUv = ( iridescenceThicknessMapTransform * vec3( IRIDESCENCE_THICKNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SHEEN_COLORMAP
	vSheenColorMapUv = ( sheenColorMapTransform * vec3( SHEEN_COLORMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	vSheenRoughnessMapUv = ( sheenRoughnessMapTransform * vec3( SHEEN_ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULARMAP
	vSpecularMapUv = ( specularMapTransform * vec3( SPECULARMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULAR_COLORMAP
	vSpecularColorMapUv = ( specularColorMapTransform * vec3( SPECULAR_COLORMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	vSpecularIntensityMapUv = ( specularIntensityMapTransform * vec3( SPECULAR_INTENSITYMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_TRANSMISSIONMAP
	vTransmissionMapUv = ( transmissionMapTransform * vec3( TRANSMISSIONMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_THICKNESSMAP
	vThicknessMapUv = ( thicknessMapTransform * vec3( THICKNESSMAP_UV, 1 ) ).xy;
#endif`,worldpos_vertex:`#if defined( USE_ENVMAP ) || defined( DISTANCE ) || defined ( USE_SHADOWMAP ) || defined ( USE_TRANSMISSION ) || NUM_SPOT_LIGHT_COORDS > 0
	vec4 worldPosition = vec4( transformed, 1.0 );
	#ifdef USE_BATCHING
		worldPosition = batchingMatrix * worldPosition;
	#endif
	#ifdef USE_INSTANCING
		worldPosition = instanceMatrix * worldPosition;
	#endif
	worldPosition = modelMatrix * worldPosition;
#endif`,background_vert:`varying vec2 vUv;
uniform mat3 uvTransform;
void main() {
	vUv = ( uvTransform * vec3( uv, 1 ) ).xy;
	gl_Position = vec4( position.xy, 1.0, 1.0 );
}`,background_frag:`uniform sampler2D t2D;
uniform float backgroundIntensity;
varying vec2 vUv;
void main() {
	vec4 texColor = texture2D( t2D, vUv );
	#ifdef DECODE_VIDEO_TEXTURE
		texColor = vec4( mix( pow( texColor.rgb * 0.9478672986 + vec3( 0.0521327014 ), vec3( 2.4 ) ), texColor.rgb * 0.0773993808, vec3( lessThanEqual( texColor.rgb, vec3( 0.04045 ) ) ) ), texColor.w );
	#endif
	texColor.rgb *= backgroundIntensity;
	gl_FragColor = texColor;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,backgroundCube_vert:`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
	gl_Position.z = gl_Position.w;
}`,backgroundCube_frag:`uniform float backgroundBlurriness;
uniform float backgroundIntensity;
uniform mat3 backgroundRotation;
varying vec3 vWorldDirection;
#include <envmap_common_pars_fragment>
#ifndef ENVMAP_TYPE_PMREM
vec3 cubeDirection( int axis, float side, vec2 uv ) {
	vec3 d = vec3( 2.0 * uv - 1.0, side );
	return axis == 0 ? d.zxy : axis == 1 ? d.yzx : d;
}
vec4 sampleBlurred( vec3 direction ) {
	vec3 a = abs( direction );
	int axis = a.x > a.z && a.x > a.y ? 0 : a.z > a.y ? 2 : 1;
	vec3 d = direction / max( max( a.x, a.y ), a.z );
	float side = d[ axis ];
	vec2 uv = 0.5 * ( axis == 0 ? d.yz : axis == 1 ? d.zx : d.xy ) + 0.5;
	float size = float( textureSize( envMap, 0 ).x );
	vec2 p = uv * size - 0.5;
	vec2 i = floor( p );
	vec2 f = p - i;
	vec2 s1 = ( 1.0 + f * ( 3.0 + f * ( 3.0 - 2.0 * f ) ) ) / 6.0;
	vec2 s0 = 1.0 - s1;
	vec2 q = 1.0 - f;
	vec2 t0 = ( i + 0.5 - q * q * q / ( 6.0 * s0 ) ) / size;
	vec2 t1 = ( i + 1.5 + f * f * f / ( 6.0 * s1 ) ) / size;
	return mix(
		mix( textureCube( envMap, cubeDirection( axis, side, t0 ) ), textureCube( envMap, cubeDirection( axis, side, vec2( t1.x, t0.y ) ) ), s1.x ),
		mix( textureCube( envMap, cubeDirection( axis, side, vec2( t0.x, t1.y ) ) ), textureCube( envMap, cubeDirection( axis, side, t1 ) ), s1.x ),
		s1.y
	);
}
#endif
void main() {
	#ifdef ENVMAP_TYPE_PMREM
		vec4 texColor = textureLod( envMap, backgroundRotation * vWorldDirection, roughnessToMip( backgroundBlurriness ) );
	#else
		vec3 direction = backgroundRotation * vWorldDirection;
		vec4 texColor;
		if ( backgroundBlurriness > 0.0 ) {
			texColor = sampleBlurred( direction );
		} else {
			texColor = textureCube( envMap, direction );
		}
	#endif
	texColor.rgb *= backgroundIntensity;
	gl_FragColor = texColor;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,cube_vert:`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
	gl_Position.z = gl_Position.w;
}`,cube_frag:`uniform samplerCube tCube;
uniform float tFlip;
uniform float opacity;
varying vec3 vWorldDirection;
void main() {
	vec4 texColor = textureCube( tCube, vec3( tFlip * vWorldDirection.x, vWorldDirection.yz ) );
	gl_FragColor = texColor;
	gl_FragColor.a *= opacity;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,depth_vert:`#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
varying vec2 vHighPrecisionZW;
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <skinbase_vertex>
	#include <morphinstance_vertex>
	#ifdef USE_DISPLACEMENTMAP
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vHighPrecisionZW = gl_Position.zw;
}`,depth_frag:`#if DEPTH_PACKING == 3200
	uniform float opacity;
#endif
#include <common>
#include <packing>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
varying vec2 vHighPrecisionZW;
void main() {
	vec4 diffuseColor = vec4( 1.0 );
	#include <clipping_planes_fragment>
	#if DEPTH_PACKING == 3200
		diffuseColor.a = opacity;
	#endif
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <logdepthbuf_fragment>
	#ifdef USE_REVERSED_DEPTH_BUFFER
		float fragCoordZ = vHighPrecisionZW[ 0 ] / vHighPrecisionZW[ 1 ];
	#else
		float fragCoordZ = 0.5 * vHighPrecisionZW[ 0 ] / vHighPrecisionZW[ 1 ] + 0.5;
	#endif
	#if DEPTH_PACKING == 3200
		gl_FragColor = vec4( vec3( 1.0 - fragCoordZ ), opacity );
	#elif DEPTH_PACKING == 3201
		gl_FragColor = packDepthToRGBA( fragCoordZ );
	#elif DEPTH_PACKING == 3202
		gl_FragColor = vec4( packDepthToRGB( fragCoordZ ), 1.0 );
	#elif DEPTH_PACKING == 3203
		gl_FragColor = vec4( packDepthToRG( fragCoordZ ), 0.0, 1.0 );
	#endif
}`,distance_vert:`#define DISTANCE
varying vec3 vWorldPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <skinbase_vertex>
	#include <morphinstance_vertex>
	#ifdef USE_DISPLACEMENTMAP
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <worldpos_vertex>
	#include <clipping_planes_vertex>
	vWorldPosition = worldPosition.xyz;
}`,distance_frag:`#define DISTANCE
uniform vec3 referencePosition;
uniform float nearDistance;
uniform float farDistance;
varying vec3 vWorldPosition;
#include <common>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( 1.0 );
	#include <clipping_planes_fragment>
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	float dist = length( vWorldPosition - referencePosition );
	dist = ( dist - nearDistance ) / ( farDistance - nearDistance );
	dist = saturate( dist );
	gl_FragColor = vec4( dist, 0.0, 0.0, 1.0 );
}`,equirect_vert:`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
}`,equirect_frag:`uniform sampler2D tEquirect;
varying vec3 vWorldDirection;
#include <common>
void main() {
	vec3 direction = normalize( vWorldDirection );
	vec2 sampleUV = equirectUv( direction );
	gl_FragColor = texture2D( tEquirect, sampleUV );
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,linedashed_vert:`uniform float scale;
attribute float lineDistance;
varying float vLineDistance;
#include <common>
#include <uv_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	vLineDistance = scale * lineDistance;
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
}`,linedashed_frag:`uniform vec3 diffuse;
uniform float opacity;
uniform float dashSize;
uniform float totalSize;
varying float vLineDistance;
#include <common>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	if ( mod( vLineDistance, totalSize ) > dashSize ) {
		discard;
	}
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
}`,meshbasic_vert:`#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#if defined ( USE_ENVMAP ) || defined ( USE_SKINNING )
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinbase_vertex>
		#include <skinnormal_vertex>
		#include <defaultnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <fog_vertex>
}`,meshbasic_frag:`uniform vec3 diffuse;
uniform float opacity;
#ifndef FLAT_SHADED
	varying vec3 vNormal;
#endif
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <fog_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	#ifdef USE_LIGHTMAP
		vec4 lightMapTexel = texture2D( lightMap, vLightMapUv );
		reflectedLight.indirectDiffuse += lightMapTexel.rgb * lightMapIntensity * RECIPROCAL_PI;
	#else
		reflectedLight.indirectDiffuse += vec3( 1.0 );
	#endif
	#include <aomap_fragment>
	reflectedLight.indirectDiffuse *= diffuseColor.rgb;
	vec3 outgoingLight = reflectedLight.indirectDiffuse;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,meshlambert_vert:`#define LAMBERT
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,meshlambert_frag:`#define LAMBERT
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float opacity;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <envmap_physical_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_lambert_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_lambert_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + totalEmissiveRadiance;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,meshmatcap_vert:`#define MATCAP
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <color_pars_vertex>
#include <displacementmap_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
	vViewPosition = - mvPosition.xyz;
}`,meshmatcap_frag:`#define MATCAP
uniform vec3 diffuse;
uniform float opacity;
uniform sampler2D matcap;
varying vec3 vViewPosition;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <normal_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	vec3 viewDir = normalize( vViewPosition );
	vec3 x = normalize( vec3( viewDir.z, 0.0, - viewDir.x ) );
	vec3 y = cross( viewDir, x );
	vec2 uv = vec2( dot( x, normal ), dot( y, normal ) ) * 0.495 + 0.5;
	#ifdef USE_MATCAP
		vec4 matcapColor = texture2D( matcap, uv );
	#else
		vec4 matcapColor = vec4( vec3( mix( 0.2, 0.8, uv.y ) ), 1.0 );
	#endif
	vec3 outgoingLight = diffuseColor.rgb * matcapColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,meshnormal_vert:`#define NORMAL
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	varying vec3 vViewPosition;
#endif
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	vViewPosition = - mvPosition.xyz;
#endif
}`,meshnormal_frag:`#define NORMAL
uniform float opacity;
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	varying vec3 vViewPosition;
#endif
#include <uv_pars_fragment>
#include <normal_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( 0.0, 0.0, 0.0, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	gl_FragColor = vec4( normalize( normal ) * 0.5 + 0.5, diffuseColor.a );
	#ifdef OPAQUE
		gl_FragColor.a = 1.0;
	#endif
}`,meshphong_vert:`#define PHONG
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,meshphong_frag:`#define PHONG
uniform vec3 diffuse;
uniform vec3 emissive;
uniform vec3 specular;
uniform float shininess;
uniform float opacity;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <envmap_physical_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_phong_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_phong_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + reflectedLight.directSpecular + reflectedLight.indirectSpecular + totalEmissiveRadiance;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,meshphysical_vert:`#define STANDARD
varying vec3 vViewPosition;
#ifdef USE_TRANSMISSION
	varying vec3 vWorldPosition;
#endif
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
#ifdef USE_TRANSMISSION
	vWorldPosition = worldPosition.xyz;
#endif
}`,meshphysical_frag:`#define STANDARD
#ifdef PHYSICAL
	#define IOR
	#define USE_SPECULAR
#endif
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float roughness;
uniform float metalness;
uniform float opacity;
#ifdef IOR
	uniform float ior;
#endif
#ifdef USE_SPECULAR
	uniform float specularIntensity;
	uniform vec3 specularColor;
	#ifdef USE_SPECULAR_COLORMAP
		uniform sampler2D specularColorMap;
	#endif
	#ifdef USE_SPECULAR_INTENSITYMAP
		uniform sampler2D specularIntensityMap;
	#endif
#endif
#ifdef USE_CLEARCOAT
	uniform float clearcoat;
	uniform float clearcoatRoughness;
#endif
#ifdef USE_DIFFUSE_ROUGHNESS
	uniform float diffuseRoughness;
	#ifdef USE_DIFFUSE_ROUGHNESSMAP
		uniform sampler2D diffuseRoughnessMap;
	#endif
#endif
#ifdef USE_DISPERSION
	uniform float dispersion;
#endif
#ifdef USE_RETROREFLECTION
	uniform float retroreflectivity;
#endif
#ifdef USE_IRIDESCENCE
	uniform float iridescence;
	uniform float iridescenceIOR;
	uniform float iridescenceThicknessMinimum;
	uniform float iridescenceThicknessMaximum;
#endif
#ifdef USE_SHEEN
	uniform vec3 sheenColor;
	uniform float sheenRoughness;
	#ifdef USE_SHEEN_COLORMAP
		uniform sampler2D sheenColorMap;
	#endif
	#ifdef USE_SHEEN_ROUGHNESSMAP
		uniform sampler2D sheenRoughnessMap;
	#endif
#endif
#ifdef USE_ANISOTROPY
	uniform vec2 anisotropyVector;
	#ifdef USE_ANISOTROPYMAP
		uniform sampler2D anisotropyMap;
	#endif
#endif
varying vec3 vViewPosition;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <iridescence_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_physical_pars_fragment>
#include <fog_pars_fragment>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_physical_pars_fragment>
#include <transmission_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <clearcoat_pars_fragment>
#include <iridescence_pars_fragment>
#include <roughnessmap_pars_fragment>
#include <metalnessmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <roughnessmap_fragment>
	#include <metalnessmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <clearcoat_normal_fragment_begin>
	#include <clearcoat_normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_physical_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 totalDiffuse = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse;
	vec3 totalSpecular = reflectedLight.directSpecular + reflectedLight.indirectSpecular;
	#include <transmission_fragment>
	vec3 outgoingLight = totalDiffuse + totalSpecular + totalEmissiveRadiance;
	#ifdef USE_SHEEN
 
		outgoingLight = outgoingLight + sheenSpecularDirect + sheenSpecularIndirect;
 
 	#endif
	#ifdef USE_CLEARCOAT
		float dotNVcc = saturate( dot( geometryClearcoatNormal, geometryViewDir ) );
		vec3 Fcc = F_Schlick( material.clearcoatF0, material.clearcoatF90, dotNVcc );
		outgoingLight = outgoingLight * ( 1.0 - material.clearcoat * Fcc ) + ( clearcoatSpecularDirect + clearcoatSpecularIndirect ) * material.clearcoat;
	#endif
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,meshtoon_vert:`#define TOON
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,meshtoon_frag:`#define TOON
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float opacity;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <gradientmap_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_toon_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_toon_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + totalEmissiveRadiance;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,points_vert:`uniform float size;
uniform float scale;
#include <common>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
#ifdef USE_POINTS_UV
	varying vec2 vUv;
	uniform mat3 uvTransform;
#endif
void main() {
	#ifdef USE_POINTS_UV
		vUv = ( uvTransform * vec3( uv, 1 ) ).xy;
	#endif
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <project_vertex>
	gl_PointSize = size;
	#ifdef USE_SIZEATTENUATION
		bool isPerspective = isPerspectiveMatrix( projectionMatrix );
		if ( isPerspective ) gl_PointSize *= ( scale / - mvPosition.z );
	#endif
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <worldpos_vertex>
	#include <fog_vertex>
}`,points_frag:`uniform vec3 diffuse;
uniform float opacity;
#include <common>
#include <color_pars_fragment>
#include <map_particle_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_particle_fragment>
	#include <color_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
}`,shadow_vert:`#include <common>
#include <batching_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <shadowmap_pars_vertex>
void main() {
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,shadow_frag:`uniform vec3 color;
uniform float opacity;
#include <common>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <logdepthbuf_pars_fragment>
#include <shadowmap_pars_fragment>
#include <shadowmask_pars_fragment>
void main() {
	#include <logdepthbuf_fragment>
	gl_FragColor = vec4( color, opacity * ( 1.0 - getShadowMask() ) );
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
}`,sprite_vert:`uniform float rotation;
uniform vec2 center;
#include <common>
#include <uv_pars_vertex>
#include <fog_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	vec4 mvPosition = modelViewMatrix[ 3 ];
	vec2 scale = vec2( length( modelMatrix[ 0 ].xyz ), length( modelMatrix[ 1 ].xyz ) );
	#ifndef USE_SIZEATTENUATION
		bool isPerspective = isPerspectiveMatrix( projectionMatrix );
		if ( isPerspective ) scale *= - mvPosition.z;
	#endif
	vec2 alignedPosition = ( position.xy - ( center - vec2( 0.5 ) ) ) * scale;
	vec2 rotatedPosition;
	rotatedPosition.x = cos( rotation ) * alignedPosition.x - sin( rotation ) * alignedPosition.y;
	rotatedPosition.y = sin( rotation ) * alignedPosition.x + cos( rotation ) * alignedPosition.y;
	mvPosition.xy += rotatedPosition;
	gl_Position = projectionMatrix * mvPosition;
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
}`,sprite_frag:`uniform vec3 diffuse;
uniform float opacity;
#include <common>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
}`},nc=class extends cr{constructor(e=1,t={}){super(e,e,t),this.isWebGLCubeRenderTarget=!0;let n={width:e,height:e,depth:1},r=[n,n,n,n,n,n];this.texture=new er(r),this._setTextureOptions(t),this.texture.isRenderTargetTexture=!0}fromEquirectangularTexture(e,t){this.texture.type=t.type,this.texture.colorSpace=t.colorSpace,this.texture.generateMipmaps=t.generateMipmaps,this.texture.minFilter=t.minFilter,this.texture.magFilter=t.magFilter;let n={uniforms:{tEquirect:{value:null}},vertexShader:`

				varying vec3 vWorldDirection;

				vec3 transformDirection( in vec3 dir, in mat4 matrix ) {

					return normalize( ( matrix * vec4( dir, 0.0 ) ).xyz );

				}

				void main() {

					vWorldDirection = transformDirection( position, modelMatrix );

					#include <begin_vertex>
					#include <project_vertex>

				}
			`,fragmentShader:`

				uniform sampler2D tEquirect;

				varying vec3 vWorldDirection;

				#include <common>

				void main() {

					vec3 direction = normalize( vWorldDirection );

					vec2 sampleUV = equirectUv( direction );

					gl_FragColor = texture2D( tEquirect, sampleUV );

				}
			`},r=new nt(5,5,5),i=new ge({name:`CubemapFromEquirect`,uniforms:fe(n.uniforms),vertexShader:n.vertexShader,fragmentShader:n.fragmentShader,side:1,blending:0});i.uniforms.tEquirect.value=t;let a=new hn(r,i),o=t.minFilter;return t.minFilter===1008&&(t.minFilter=ca),new ct(1,10,this).update(e,a),t.minFilter=o,a.geometry.dispose(),a.material.dispose(),this}clear(e,t=!0,n=!0,r=!0){let i=e.getRenderTarget();for(let i=0;i<6;i++)e.setRenderTarget(this,i),e.clear(t,n,r);e.setRenderTarget(i)}},rc=class{constructor(e,t){this._renderer=e,this._name=t,this._cubeCamera=new ct(1,10,null),this._boxMesh=new hn(new nt(5,5,5),null),this._cubemapMaterial=null,this._equirectMaterial=null}fromTexture(e,t){let n;return e.mapping===301||e.mapping===302?(this._cubemapMaterial===null&&(this._cubemapMaterial=sc(this._name)),n=this._cubemapMaterial,n.uniforms.flipEnvMap.value=e.isRenderTargetTexture===!1?-1:1):(this._equirectMaterial===null&&(this._equirectMaterial=oc(this._name)),n=this._equirectMaterial),n.uniforms.envMap.value=e,this.render(t,0,n),t}render(e,t,n){let r=this._boxMesh,i=this._cubeCamera;r.material=n,i.renderTarget=e,i.activeMipmapLevel=t;let a=e.width>>t;e.viewport.set(0,0,a,a),i.update(this._renderer,r),e.viewport.set(0,0,e.width,e.height)}compileCubemapShader(){this._cubemapMaterial===null&&(this._cubemapMaterial=sc(this._name),this._compileMaterial(this._cubemapMaterial))}compileEquirectangularShader(){this._equirectMaterial===null&&(this._equirectMaterial=oc(this._name),this._compileMaterial(this._equirectMaterial))}dispose(){this._cubemapMaterial!==null&&this._cubemapMaterial.dispose(),this._equirectMaterial!==null&&this._equirectMaterial.dispose(),this._boxMesh.geometry.dispose()}_compileMaterial(e){this._boxMesh.material=e,this._renderer.compile(this._boxMesh,this._cubeCamera.children[0])}};function ic(e,t,n){return new nc(e,{minFilter:lo,generateMipmaps:t,type:ro,colorSpace:_n,depthBuffer:n})}function ac(e,t,n){return new ge({name:e,uniforms:t,vertexShader:Y.cube_vert,fragmentShader:n,side:1,blending:0,depthTest:!1,depthWrite:!1})}function oc(e){return ac(e+`EquirectangularToCubemap`,{envMap:{value:null}},`

		varying vec3 vWorldDirection;

		uniform sampler2D envMap;

		#include <common>

		void main() {

			// Average four subpixel samples to preserve small, bright features.
			vec3 direction = normalize( vWorldDirection );
			vec3 dx = dFdx( direction ) * 0.25;
			vec3 dy = dFdy( direction ) * 0.25;

			vec3 color = textureLod( envMap, equirectUv( normalize( direction - dx - dy ) ), 0.0 ).rgb;
			color += textureLod( envMap, equirectUv( normalize( direction + dx - dy ) ), 0.0 ).rgb;
			color += textureLod( envMap, equirectUv( normalize( direction - dx + dy ) ), 0.0 ).rgb;
			color += textureLod( envMap, equirectUv( normalize( direction + dx + dy ) ), 0.0 ).rgb;
			gl_FragColor = vec4( color * 0.25, 1.0 );

		}
	`)}function sc(e){return ac(e+`CubemapToCubemap`,{envMap:{value:null},flipEnvMap:{value:-1}},`

		varying vec3 vWorldDirection;

		uniform samplerCube envMap;
		uniform float flipEnvMap;

		void main() {

			gl_FragColor = vec4( textureLod( envMap, vec3( flipEnvMap * vWorldDirection.x, vWorldDirection.yz ), 0.0 ).rgb, 1.0 );

		}
	`)}var cc=256,lc=256,uc=512,dc=class{constructor(e){this._cubeMapGenerator=new rc(e,`BackgroundBlur`),this._sourceTarget=null,this._blurMaterial=null}fromTexture(e,t,n=null){let r=t*9-1,i=(r<0?Math.max(r+1,0):2**r)/64,a=Math.min(Math.max(ri(6/i),16),cc),o=Math.min(2*a,lc),s=2/o,c=2/a,l=Math.max(Math.sqrt(Math.max(i*i-c*c/3-s*s/6,0)),.25*c);n!==null&&n.width!==a&&(n.dispose(),n=null),n===null&&(n=ic(a,!1,!1),n.texture.minFilter=ca);let u=this._getSourceTarget(e);this._blurMaterial===null&&(this._blurMaterial=ac(`BackgroundBlur`,{envMap:{value:null},falloff:{value:0},level:{value:0},sourceSize:{value:0},radius:{value:0}},`

		#include <common>

		uniform samplerCube envMap;
		uniform float falloff;
		uniform float level;
		uniform int sourceSize;
		uniform int radius;

		varying vec3 vWorldDirection;

		// The texels of a cube map get smaller towards the edges of a face.
		// Taps read a coarser level there, so that they do not skip texels.
		vec3 sampleSource( vec3 tap ) {

			vec3 a = abs( tap );

			float m = max( a.x, max( a.y, a.z ) );

			return textureLod( envMap, tap, m < 1.0 ? level - 2.0 * log2( m ) : level ).rgb;

		}

		void main() {

			vec3 direction = normalize( vWorldDirection );
			float spacing = 2.0 / float( sourceSize );
			vec3 color = vec3( 0.0 );
			float weightSum = 0.0;

			if ( radius > 0 ) {

				vec3 up = abs( direction.z ) < 0.999 ? vec3( 0.0, 0.0, 1.0 ) : vec3( 1.0, 0.0, 0.0 );
				vec3 tangent = normalize( cross( up, direction ) );
				vec3 bitangent = cross( direction, tangent );

				// Weight tangent-plane taps by angular Gaussian and solid angle.
				// Uniform bounds prevent loop unrolling.
				int radius2 = radius * radius;

				for ( int i = - radius; i <= radius; i ++ ) {

					int jMax = int( sqrt( float( radius2 - i * i ) + 0.5 ) );
					float ox = float( i ) * spacing;
					vec3 row = direction + ox * tangent;

					for ( int j = 0; j <= jMax; j ++ ) {

						float oy = float( j ) * spacing;
						float r2 = ox * ox + oy * oy;
						float theta = atan( sqrt( r2 ) );
						float invR = inversesqrt( 1.0 + r2 );
						float weight = exp( falloff * theta * theta ) * invR * invR * invR;
						vec3 dy = oy * bitangent;

						color += weight * sampleSource( row + dy );
						weightSum += weight;

						// Mirrored taps share Gaussian and solid angle weights.
						if ( j > 0 ) {

							color += weight * sampleSource( row - dy );
							weightSum += weight;

						}

					}

				}

			} else {

				// Wide blurs pair every texel of the source with its antipode.
				for ( int axis = 0; axis < 3; axis ++ ) {

					for ( int y = 0; y < sourceSize; y ++ ) {

						for ( int x = 0; x < sourceSize; x ++ ) {

							vec2 st = ( vec2( float( x ), float( y ) ) + 0.5 ) * spacing - 1.0;

							vec3 d = axis == 0 ? vec3( 1.0, st ) : axis == 1 ? vec3( st.x, 1.0, st.y ) : vec3( st, 1.0 );
							float r2 = dot( d, d );
							float solidAngle = inversesqrt( r2 * r2 * r2 );
							float theta = acos( clamp( dot( direction, d * inversesqrt( r2 ) ), - 1.0, 1.0 ) );
							float weight = exp( falloff * theta * theta ) * solidAngle;

							color += weight * textureLod( envMap, d, level ).rgb;
							weightSum += weight;

							theta = PI - theta;
							weight = exp( falloff * theta * theta ) * solidAngle;

							color += weight * textureLod( envMap, - d, level ).rgb;
							weightSum += weight;

						}

					}

				}

			}

			gl_FragColor = vec4( color / weightSum, 1.0 );

		}
	`));let d=this._blurMaterial.uniforms;return d.envMap.value=u.texture,d.falloff.value=-.5/(l*l),d.level.value=Math.log2(u.width/o),d.sourceSize.value=o,d.radius.value=a>16?Math.ceil(4*l/s):0,this._cubeMapGenerator.render(n,0,this._blurMaterial),n}dispose(){this._sourceTarget!==null&&this._sourceTarget.dispose(),this._blurMaterial!==null&&this._blurMaterial.dispose(),this._cubeMapGenerator.dispose()}_getSourceTarget(e){let t=e.image,n=e.mapping===301||e.mapping===302?t[0].width||t[0].image.width:t.width/8,r=Math.min(Math.max(ri(n),lc),uc);return this._sourceTarget!==null&&this._sourceTarget.width!==r&&(this._sourceTarget.dispose(),this._sourceTarget=null),this._sourceTarget===null&&(this._sourceTarget=ic(r,!0,!1)),this._cubeMapGenerator.fromTexture(e,this._sourceTarget),this._sourceTarget}},X={common:{diffuse:{value:new R(0xffffff)},opacity:{value:1},map:{value:null},mapTransform:{value:new bn},alphaMap:{value:null},alphaMapTransform:{value:new bn},alphaTest:{value:0}},specularmap:{specularMap:{value:null},specularMapTransform:{value:new bn}},envmap:{envMap:{value:null},envMapRotation:{value:new bn},reflectivity:{value:1},ior:{value:1.5},refractionRatio:{value:.98},dfgLUT:{value:null}},aomap:{aoMap:{value:null},aoMapIntensity:{value:1},aoMapTransform:{value:new bn}},lightmap:{lightMap:{value:null},lightMapIntensity:{value:1},lightMapTransform:{value:new bn}},bumpmap:{bumpMap:{value:null},bumpMapTransform:{value:new bn},bumpScale:{value:1}},normalmap:{normalMap:{value:null},normalMapTransform:{value:new bn},normalScale:{value:new gt(1,1)}},displacementmap:{displacementMap:{value:null},displacementMapTransform:{value:new bn},displacementScale:{value:1},displacementBias:{value:0}},emissivemap:{emissiveMap:{value:null},emissiveMapTransform:{value:new bn}},metalnessmap:{metalnessMap:{value:null},metalnessMapTransform:{value:new bn}},roughnessmap:{roughnessMap:{value:null},roughnessMapTransform:{value:new bn}},gradientmap:{gradientMap:{value:null}},fog:{fogDensity:{value:25e-5},fogNear:{value:1},fogFar:{value:2e3},fogColor:{value:new R(0xffffff)}},lights:{ambientLightColor:{value:[]},sunLights:{value:[],properties:{direction:{},color:{}}},sunLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{}}},sunShadowMatrix:{value:[]},sunShadowCascade:{value:[]},directionalLights:{value:[],properties:{direction:{},color:{}}},directionalLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{}}},directionalShadowMatrix:{value:[]},spotLights:{value:[],properties:{color:{},position:{},direction:{},distance:{},coneCos:{},penumbraCos:{},decay:{}}},spotLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{}}},spotLightMap:{value:[]},spotLightMatrix:{value:[]},pointLights:{value:[],properties:{color:{},position:{},decay:{},distance:{}}},pointLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{},shadowCameraNear:{},shadowCameraFar:{}}},pointShadowMatrix:{value:[]},hemisphereLights:{value:[],properties:{direction:{},skyColor:{},groundColor:{}}},rectAreaLights:{value:[],properties:{color:{},position:{},width:{},height:{}}},ltc_1:{value:null},ltc_2:{value:null},probesSH:{value:[]},probesMin:{value:[]},probesMax:{value:[]},probesResolution:{value:[]},probesIntensity:{value:[]}},points:{diffuse:{value:new R(0xffffff)},opacity:{value:1},size:{value:1},scale:{value:1},map:{value:null},alphaMap:{value:null},alphaMapTransform:{value:new bn},alphaTest:{value:0},uvTransform:{value:new bn}},sprite:{diffuse:{value:new R(0xffffff)},opacity:{value:1},center:{value:new gt(.5,.5)},rotation:{value:0},map:{value:null},mapTransform:{value:new bn},alphaMap:{value:null},alphaMapTransform:{value:new bn},alphaTest:{value:0}}},fc={basic:{uniforms:si([X.common,X.specularmap,X.envmap,X.aomap,X.lightmap,X.fog]),vertexShader:Y.meshbasic_vert,fragmentShader:Y.meshbasic_frag},lambert:{uniforms:si([X.common,X.specularmap,X.envmap,X.aomap,X.lightmap,X.emissivemap,X.bumpmap,X.normalmap,X.displacementmap,X.fog,X.lights,{emissive:{value:new R(0)},envMapIntensity:{value:1}}]),vertexShader:Y.meshlambert_vert,fragmentShader:Y.meshlambert_frag},phong:{uniforms:si([X.common,X.specularmap,X.envmap,X.aomap,X.lightmap,X.emissivemap,X.bumpmap,X.normalmap,X.displacementmap,X.fog,X.lights,{emissive:{value:new R(0)},specular:{value:new R(1118481)},shininess:{value:30},envMapIntensity:{value:1}}]),vertexShader:Y.meshphong_vert,fragmentShader:Y.meshphong_frag},standard:{uniforms:si([X.common,X.envmap,X.aomap,X.lightmap,X.emissivemap,X.bumpmap,X.normalmap,X.displacementmap,X.roughnessmap,X.metalnessmap,X.fog,X.lights,{emissive:{value:new R(0)},roughness:{value:1},metalness:{value:0},envMapIntensity:{value:1}}]),vertexShader:Y.meshphysical_vert,fragmentShader:Y.meshphysical_frag},toon:{uniforms:si([X.common,X.aomap,X.lightmap,X.emissivemap,X.bumpmap,X.normalmap,X.displacementmap,X.gradientmap,X.fog,X.lights,{emissive:{value:new R(0)}}]),vertexShader:Y.meshtoon_vert,fragmentShader:Y.meshtoon_frag},matcap:{uniforms:si([X.common,X.bumpmap,X.normalmap,X.displacementmap,X.fog,{matcap:{value:null}}]),vertexShader:Y.meshmatcap_vert,fragmentShader:Y.meshmatcap_frag},points:{uniforms:si([X.points,X.fog]),vertexShader:Y.points_vert,fragmentShader:Y.points_frag},dashed:{uniforms:si([X.common,X.fog,{scale:{value:1},dashSize:{value:1},totalSize:{value:2}}]),vertexShader:Y.linedashed_vert,fragmentShader:Y.linedashed_frag},depth:{uniforms:si([X.common,X.displacementmap]),vertexShader:Y.depth_vert,fragmentShader:Y.depth_frag},normal:{uniforms:si([X.common,X.bumpmap,X.normalmap,X.displacementmap,{opacity:{value:1}}]),vertexShader:Y.meshnormal_vert,fragmentShader:Y.meshnormal_frag},sprite:{uniforms:si([X.sprite,X.fog]),vertexShader:Y.sprite_vert,fragmentShader:Y.sprite_frag},background:{uniforms:{uvTransform:{value:new bn},t2D:{value:null},backgroundIntensity:{value:1}},vertexShader:Y.background_vert,fragmentShader:Y.background_frag},backgroundCube:{uniforms:{envMap:{value:null},backgroundBlurriness:{value:0},backgroundIntensity:{value:1},backgroundRotation:{value:new bn}},vertexShader:Y.backgroundCube_vert,fragmentShader:Y.backgroundCube_frag},cube:{uniforms:{tCube:{value:null},tFlip:{value:-1},opacity:{value:1}},vertexShader:Y.cube_vert,fragmentShader:Y.cube_frag},equirect:{uniforms:{tEquirect:{value:null}},vertexShader:Y.equirect_vert,fragmentShader:Y.equirect_frag},distance:{uniforms:si([X.common,X.displacementmap,{referencePosition:{value:new Ca},nearDistance:{value:1},farDistance:{value:1e3}}]),vertexShader:Y.distance_vert,fragmentShader:Y.distance_frag},shadow:{uniforms:si([X.lights,X.fog,{color:{value:new R(0)},opacity:{value:1}}]),vertexShader:Y.shadow_vert,fragmentShader:Y.shadow_frag}};fc.physical={uniforms:si([fc.standard.uniforms,{clearcoat:{value:0},clearcoatMap:{value:null},clearcoatMapTransform:{value:new bn},clearcoatNormalMap:{value:null},clearcoatNormalMapTransform:{value:new bn},clearcoatNormalScale:{value:new gt(1,1)},clearcoatRoughness:{value:0},clearcoatRoughnessMap:{value:null},clearcoatRoughnessMapTransform:{value:new bn},diffuseRoughness:{value:0},diffuseRoughnessMap:{value:null},diffuseRoughnessMapTransform:{value:new bn},dispersion:{value:0},retroreflectivity:{value:0},iridescence:{value:0},iridescenceMap:{value:null},iridescenceMapTransform:{value:new bn},iridescenceIOR:{value:1.3},iridescenceThicknessMinimum:{value:100},iridescenceThicknessMaximum:{value:400},iridescenceThicknessMap:{value:null},iridescenceThicknessMapTransform:{value:new bn},sheen:{value:0},sheenColor:{value:new R(0)},sheenColorMap:{value:null},sheenColorMapTransform:{value:new bn},sheenRoughness:{value:1},sheenRoughnessMap:{value:null},sheenRoughnessMapTransform:{value:new bn},transmission:{value:0},transmissionMap:{value:null},transmissionMapTransform:{value:new bn},transmissionSamplerSize:{value:new gt},transmissionSamplerMap:{value:null},thickness:{value:0},thicknessMap:{value:null},thicknessMapTransform:{value:new bn},attenuationDistance:{value:0},attenuationColor:{value:new R(0)},specularColor:{value:new R(1,1,1)},specularColorMap:{value:null},specularColorMapTransform:{value:new bn},specularIntensity:{value:1},specularIntensityMap:{value:null},specularIntensityMapTransform:{value:new bn},anisotropyVector:{value:new gt},anisotropyMap:{value:null},anisotropyMapTransform:{value:new bn}}]),vertexShader:Y.meshphysical_vert,fragmentShader:Y.meshphysical_frag};var pc={r:0,b:0,g:0},mc=new xn,hc=new bn;hc.set(-1,0,0,0,1,0,0,0,1);function gc(e,t,n,r,i,a){let o=new R(0),s=i===!0?0:1,c,l,u=null,d=0,f=null,p=new WeakMap,m=null;function h(n){let r=n.isScene===!0?n.background:null;if(r&&r.isTexture){let i=r.mapping;r=(i===301||i===302||i===303||i===304)&&n.backgroundBlurriness>0&&r.isPMREMTexture===!1?function(t){let n=t.background,r=p.get(t);r===void 0&&(r={texture:null,version:0,blurriness:0,renderTarget:null,onTextureDispose:function(){r.texture.removeEventListener(`dispose`,r.onTextureDispose),r.texture=null,r.renderTarget.dispose(),r.renderTarget=null}},p.set(t,r));let i=t.backgroundBlurriness;if(r.texture!==n||r.version!==n.pmremVersion||r.blurriness!==i){let t=n.image;if(!(t&&(n.isCubeTexture===!0?t.length===6&&t.includes(void 0)===!1:t.height>0)))return null;m===null&&(m=new dc(e)),r.renderTarget=m.fromTexture(n,i,r.renderTarget),r.texture!==n&&(r.texture!==null&&r.texture.removeEventListener(`dispose`,r.onTextureDispose),n.addEventListener(`dispose`,r.onTextureDispose),r.texture=n),r.version=n.pmremVersion,r.blurriness=i}return r.renderTarget.texture}(n):t.get(r)}return r}function g(t,r){t.getRGB(pc,ai(e)),n.buffers.color.setClear(pc.r,pc.g,pc.b,r,a)}return{getClearColor:function(){return o},setClearColor:function(e,t=1){o.set(e),s=t,g(o,s)},getClearAlpha:function(){return s},setClearAlpha:function(e){s=e,g(o,s)},render:function(t){let r=!1,i=h(t);i===null?g(o,s):i&&i.isColor&&(g(i,1),r=!0);let c=e.xr.getEnvironmentBlendMode();c===`additive`?n.buffers.color.setClear(0,0,0,1,a):c===`alpha-blend`&&n.buffers.color.setClear(0,0,0,0,a),(e.autoClear||r)&&(n.buffers.depth.setTest(!0),n.buffers.depth.setMask(!0),n.buffers.color.setMask(!0),e.clear(e.autoClearColor,e.autoClearDepth,e.autoClearStencil))},addToRenderList:function(t,n){let i=h(n);i&&i.isCubeTexture?(l===void 0&&(l=new hn(new nt(1,1,1),new ge({name:`BackgroundCubeMaterial`,uniforms:fe(fc.backgroundCube.uniforms),vertexShader:fc.backgroundCube.vertexShader,fragmentShader:fc.backgroundCube.fragmentShader,side:1,depthTest:!1,depthWrite:!1,fog:!1,allowOverride:!1})),l.geometry.deleteAttribute(`normal`),l.geometry.deleteAttribute(`uv`),l.onBeforeRender=function(e,t,n){this.matrixWorld.copyPosition(n.matrixWorld)},Object.defineProperty(l.material,"envMap",{get:function(){return this.uniforms.envMap.value}}),r.update(l)),l.material.uniforms.envMap.value=i,l.material.uniforms.backgroundBlurriness.value=n.backgroundBlurriness,l.material.uniforms.backgroundIntensity.value=n.backgroundIntensity,l.material.uniforms.backgroundRotation.value.setFromMatrix4(mc.makeRotationFromEuler(n.backgroundRotation)).transpose(),i.isRenderTargetTexture===!1&&l.material.uniforms.backgroundRotation.value.premultiply(hc),l.material.toneMapped=yo.getTransfer(i.colorSpace)!==nn,(u!==i||d!==i.version||f!==e.toneMapping)&&(l.material.needsUpdate=!0,u=i,d=i.version,f=e.toneMapping),l.layers.enableAll(),t.unshift(l,l.geometry,l.material,0,0,null)):i&&i.isTexture&&(c===void 0&&(c=new hn(new Tt(2,2),new ge({name:`BackgroundMaterial`,uniforms:fe(fc.background.uniforms),vertexShader:fc.background.vertexShader,fragmentShader:fc.background.fragmentShader,side:0,depthTest:!1,depthWrite:!1,fog:!1,allowOverride:!1})),c.geometry.deleteAttribute(`normal`),Object.defineProperty(c.material,"map",{get:function(){return this.uniforms.t2D.value}}),r.update(c)),c.material.uniforms.t2D.value=i,c.material.uniforms.backgroundIntensity.value=n.backgroundIntensity,c.material.toneMapped=yo.getTransfer(i.colorSpace)!==nn,i.matrixAutoUpdate===!0&&i.updateMatrix(),c.material.uniforms.uvTransform.value.copy(i.matrix),(u!==i||d!==i.version||f!==e.toneMapping)&&(c.material.needsUpdate=!0,u=i,d=i.version,f=e.toneMapping),c.layers.enableAll(),t.unshift(c,c.geometry,c.material,0,0,null))},dispose:function(){l!==void 0&&(l.geometry.dispose(),l.material.dispose(),l=void 0),c!==void 0&&(c.geometry.dispose(),c.material.dispose(),c=void 0),p=new WeakMap,m!==null&&(m.dispose(),m=null)}}}function _c(e,t){let n=e.getParameter(e.MAX_VERTEX_ATTRIBS),r={},i=l(null),a=i,o=!1;function s(t){return e.bindVertexArray(t)}function c(t){return e.deleteVertexArray(t)}function l(e){let t=[],r=[],i=[];for(let e=0;e<n;e++)t[e]=0,r[e]=0,i[e]=0;return{geometry:null,program:null,wireframe:!1,newAttributes:t,enabledAttributes:r,attributeDivisors:i,object:e,attributes:{},index:null}}function u(){let e=a.newAttributes;for(let t=0,n=e.length;t<n;t++)e[t]=0}function d(e){f(e,0)}function f(t,n){let r=a.newAttributes,i=a.enabledAttributes,o=a.attributeDivisors;r[t]=1,i[t]===0&&(e.enableVertexAttribArray(t),i[t]=1),o[t]!==n&&(e.vertexAttribDivisor(t,n),o[t]=n)}function p(){let t=a.newAttributes,n=a.enabledAttributes;for(let r=0,i=n.length;r<i;r++)n[r]!==t[r]&&(e.disableVertexAttribArray(r),n[r]=0)}function m(t,n,r,i,a,o,s){s===!0?e.vertexAttribIPointer(t,n,r,a,o):e.vertexAttribPointer(t,n,r,i,a,o)}function h(){g(),o=!0,a!==i&&(a=i,s(a.object))}function g(){i.geometry=null,i.program=null,i.wireframe=!1}return{setup:function(n,i,c,h,g){let _=!1,v=function(t,n,i,a){let o=a.wireframe===!0,s=r[n.id];s===void 0&&(s={},r[n.id]=s);let c=t.isInstancedMesh===!0?t.id:0,u=s[c];u===void 0&&(u={},s[c]=u);let d=u[i.id];d===void 0&&(d={},u[i.id]=d);let f=d[o];return f===void 0&&(f=l(e.createVertexArray()),d[o]=f),f}(n,h,c,i);a!==v&&(a=v,s(a.object)),(_=function(e,t,n,r){let i=a.attributes,o=t.attributes,s=0,c=n.getAttributes();for(let t in c)if(c[t].location>=0){let n=i[t],r=o[t];if(r===void 0&&(t===`instanceMatrix`&&e.instanceMatrix&&(r=e.instanceMatrix),t===`instanceColor`&&e.instanceColor&&(r=e.instanceColor)),n===void 0||n.attribute!==r||r&&n.data!==r.data)return!0;s++}return a.attributesNum!==s||a.index!==r}(n,h,c,g))&&function(e,t,n,r){let i={},o=t.attributes,s=0,c=n.getAttributes();for(let t in c)if(c[t].location>=0){let n=o[t];n===void 0&&(t===`instanceMatrix`&&e.instanceMatrix&&(n=e.instanceMatrix),t===`instanceColor`&&e.instanceColor&&(n=e.instanceColor));let r={};r.attribute=n,n&&n.data&&(r.data=n.data),i[t]=r,s++}a.attributes=i,a.attributesNum=s,a.index=r}(n,h,c,g),g!==null&&t.update(g,e.ELEMENT_ARRAY_BUFFER),(_||o)&&(o=!1,function(n,r,i,a){u();let o=a.attributes,s=i.getAttributes(),c=r.defaultAttributeValues;for(let r in s){let i=s[r];if(i.location>=0){let s=o[r];if(s===void 0&&(r===`instanceMatrix`&&n.instanceMatrix&&(s=n.instanceMatrix),r===`instanceColor`&&n.instanceColor&&(s=n.instanceColor)),s!==void 0){let r=s.normalized,o=s.itemSize,c=t.get(s);if(c===void 0)continue;let l=c.buffer,u=c.type,p=c.bytesPerElement,h=u===e.INT||u===e.UNSIGNED_INT||s.gpuType===1013;if(s.isInterleavedBufferAttribute){let t=s.data,c=t.isInterleavedBuffer===!0?t.stride:t.itemSize,g=s.offset;if(t.isInstancedInterleavedBuffer||t.isInstancedBufferAttribute){for(let e=0;e<i.locationSize;e++)f(i.location+e,t.meshPerAttribute);n.isInstancedMesh!==!0&&a._maxInstanceCount===void 0&&(a._maxInstanceCount=t.meshPerAttribute*t.count)}else for(let e=0;e<i.locationSize;e++)d(i.location+e);e.bindBuffer(e.ARRAY_BUFFER,l);for(let e=0;e<i.locationSize;e++)m(i.location+e,o/i.locationSize,u,r,c*p,(g+o/i.locationSize*e)*p,h)}else{if(s.isInstancedBufferAttribute){for(let e=0;e<i.locationSize;e++)f(i.location+e,s.meshPerAttribute);n.isInstancedMesh!==!0&&a._maxInstanceCount===void 0&&(a._maxInstanceCount=s.meshPerAttribute*s.count)}else for(let e=0;e<i.locationSize;e++)d(i.location+e);e.bindBuffer(e.ARRAY_BUFFER,l);for(let e=0;e<i.locationSize;e++)m(i.location+e,o/i.locationSize,u,r,o*p,o/i.locationSize*e*p,h)}}else if(c!==void 0){let t=c[r];if(t!==void 0)switch(t.length){case 2:e.vertexAttrib2fv(i.location,t);break;case 3:e.vertexAttrib3fv(i.location,t);break;case 4:e.vertexAttrib4fv(i.location,t);break;default:e.vertexAttrib1fv(i.location,t)}}}}p()}(n,i,c,h),g!==null&&e.bindBuffer(e.ELEMENT_ARRAY_BUFFER,t.get(g).buffer))},reset:h,resetDefaultState:g,dispose:function(){h();for(let e in r){let t=r[e];for(let e in t){let n=t[e];for(let e in n){let t=n[e];for(let e in t)c(t[e].object),delete t[e];delete n[e]}}delete r[e]}},releaseStatesOfGeometry:function(e){if(r[e.id]===void 0)return;let t=r[e.id];for(let e in t){let n=t[e];for(let e in n){let t=n[e];for(let e in t)c(t[e].object),delete t[e];delete n[e]}}delete r[e.id]},releaseStatesOfObject:function(e){for(let t in r){let n=r[t],i=e.isInstancedMesh===!0?e.id:0,a=n[i];if(a!==void 0){for(let e in a){let t=a[e];for(let e in t)c(t[e].object),delete t[e];delete a[e]}delete n[i],Object.keys(n).length===0&&delete r[t]}}},releaseStatesOfProgram:function(e){for(let t in r){let n=r[t];for(let t in n){let r=n[t];if(r[e.id]===void 0)continue;let i=r[e.id];for(let e in i)c(i[e].object),delete i[e];delete r[e.id]}}},initAttributes:u,enableAttribute:d,disableUnusedAttributes:p}}function vc(e,t,n){let r;this.setMode=function(e){r=e},this.render=function(t,i){e.drawArrays(r,t,i),n.update(i,r,1)},this.renderInstances=function(t,i,a){a!==0&&(e.drawArraysInstanced(r,t,i,a),n.update(i,r,a))},this.renderMultiDraw=function(e,i,a){if(a===0)return;t.get(`WEBGL_multi_draw`).multiDrawArraysWEBGL(r,e,0,i,0,a);let o=0;for(let e=0;e<a;e++)o+=i[e];n.update(o,r,1)}}function yc(e,t,n,r){let i;function a(t){if(t===`highp`){if(e.getShaderPrecisionFormat(e.VERTEX_SHADER,e.HIGH_FLOAT).precision>0&&e.getShaderPrecisionFormat(e.FRAGMENT_SHADER,e.HIGH_FLOAT).precision>0)return`highp`;t=`mediump`}return t===`mediump`&&e.getShaderPrecisionFormat(e.VERTEX_SHADER,e.MEDIUM_FLOAT).precision>0&&e.getShaderPrecisionFormat(e.FRAGMENT_SHADER,e.MEDIUM_FLOAT).precision>0?`mediump`:`lowp`}let o=n.precision===void 0?`highp`:n.precision,s=a(o);s!==o&&(li(`WebGLRenderer:`,o,`not supported, using`,s,`instead.`),o=s);let c=n.reversedDepthBuffer===!0&&t.has(`EXT_clip_control`),l=n.logarithmicDepthBuffer===!0&&c===!1;n.reversedDepthBuffer===!0&&c===!1&&li(`WebGLRenderer: Unable to use reversed depth buffer due to missing EXT_clip_control extension. Fallback to default depth buffer.`),n.logarithmicDepthBuffer===!0&&c===!0&&li(`WebGLRenderer: Logarithmic depth buffer is ignored when reversed depth buffer is enabled.`);let u=e.getParameter(e.MAX_TEXTURE_IMAGE_UNITS),d=e.getParameter(e.MAX_VERTEX_TEXTURE_IMAGE_UNITS),f=e.getParameter(e.MAX_TEXTURE_SIZE),p=e.getParameter(e.MAX_CUBE_MAP_TEXTURE_SIZE),m=e.getParameter(e.MAX_VERTEX_ATTRIBS),h=e.getParameter(e.MAX_VERTEX_UNIFORM_VECTORS),g=e.getParameter(e.MAX_VARYING_VECTORS),_=e.getParameter(e.MAX_FRAGMENT_UNIFORM_VECTORS),v=e.getParameter(e.MAX_SAMPLES),y=e.getParameter(e.SAMPLES);return{isWebGL2:!0,getMaxAnisotropy:function(){if(i!==void 0)return i;if(t.has(`EXT_texture_filter_anisotropic`)===!0){let n=t.get(`EXT_texture_filter_anisotropic`);i=e.getParameter(n.MAX_TEXTURE_MAX_ANISOTROPY_EXT)}else i=0;return i},getMaxPrecision:a,textureFormatReadable:function(t){return t===1023||r.convert(t)===e.getParameter(e.IMPLEMENTATION_COLOR_READ_FORMAT)},textureTypeReadable:function(n){let i=n===1016&&(t.has(`EXT_color_buffer_half_float`)||t.has(`EXT_color_buffer_float`));return!(n!==1009&&n!==1015&&!i&&r.convert(n)!==e.getParameter(e.IMPLEMENTATION_COLOR_READ_TYPE))},precision:o,logarithmicDepthBuffer:l,reversedDepthBuffer:c,maxTextures:u,maxVertexTextures:d,maxTextureSize:f,maxCubemapSize:p,maxAttributes:m,maxVertexUniforms:h,maxVaryings:g,maxFragmentUniforms:_,maxSamples:v,samples:y}}function bc(e){let t=this,n=null,r=0,i=!1,a=!1,o=new St,s=new bn,c={value:null,needsUpdate:!1};this.uniform=c,this.numPlanes=0,this.numIntersection=0,this.init=function(e,t){let n=e.length!==0||t||r!==0||i;return i=t,r=e.length,n},this.beginShadows=function(){a=!0,l(null)},this.endShadows=function(){a=!1},this.setGlobalState=function(e,t){n=l(e,t,0)},this.setState=function(o,s,u){let d=o.clippingPlanes,f=o.clipIntersection,p=o.clipShadows,m=e.get(o);if(!i||d===null||d.length===0||a&&!p)a?l(null):(c.value!==n&&(c.value=n,c.needsUpdate=r>0),t.numPlanes=r,t.numIntersection=0);else{let e=a?0:r,t=e*4,i=m.clippingState||null;c.value=i,i=l(d,s,t,u);for(let e=0;e!==t;++e)i[e]=n[e];m.clippingState=i,this.numIntersection=f?this.numPlanes:0,this.numPlanes+=e}};function l(e,n,r,i){let a=e===null?0:e.length,l=null;if(a!==0){if(l=c.value,i!==!0||l===null){let t=r+a*4,i=n.matrixWorldInverse;s.getNormalMatrix(i),(l===null||l.length<t)&&(l=new Float32Array(t));for(let t=0,n=r;t!==a;++t,n+=4)o.copy(e[t]).applyMatrix4(i,s),o.normal.toArray(l,n),l[n+3]=o.constant}c.value=l,c.needsUpdate=!0}return t.numPlanes=a,t.numIntersection=0,l}}var xc=256,Sc=3,Cc=20,wc=256,Tc=16,Ec=3,el=new Ca,tl=new R,nl=class e{constructor(e){this._renderer=e,this._cubeSize=0,this._sourceTarget=null,this._cubeMapGenerator=new rc(e,`PMREM`),this._blurMaterial=null,this._ggxMaterial=null,this._integrationMaterial=null}fromScene(e,t=0,n=.1,r=100,i={}){let{size:a=256,position:o=el}=i,s=this._renderer;this._setSize(a);let c=this._allocateTarget(),l=this._getSourceTarget(!0);t>0&&(l.texture.mipmapsAutoUpdate=!1);let u=s.autoClear,d=s.autoClearColor,f=s.autoClearDepth,p=s.autoClearStencil,m=e.background;s.autoClear=!0,s.autoClearColor=!0,s.autoClearDepth=!0,s.autoClearStencil=!0,m===null&&(e.background=s.getClearColor(tl));let h=new ct(n,r,l);return h.position.copy(o),h.update(s,e),s.autoClear=u,s.autoClearColor=d,s.autoClearDepth=f,s.autoClearStencil=p,e.background=m,t>0&&(l.texture.mipmapsAutoUpdate=!0,this._blur(c,t)),this._applyPMREM(c),c}fromEquirectangular(e,t=null){return this._fromTexture(e,t)}fromCubemap(e,t=null){return this._fromTexture(e,t)}compileCubemapShader(){this._cubeMapGenerator.compileCubemapShader()}compileEquirectangularShader(){this._cubeMapGenerator.compileEquirectangularShader()}dispose(){this._sourceTarget!==null&&this._sourceTarget.dispose(),this._blurMaterial!==null&&this._blurMaterial.dispose(),this._ggxMaterial!==null&&this._ggxMaterial.dispose(),this._integrationMaterial!==null&&this._integrationMaterial.dispose(),this._cubeMapGenerator.dispose()}static lodToRoughness(e,t){return t>0?1-Math.sqrt(1-e/t):0}_setSize(e){this._cubeSize=Math.max(xc,ri(e))}_fromTexture(e,t){e.mapping===301||e.mapping===302?this._setSize(e.image.length===0?xc:e.image[0].width||e.image[0].image.width):this._setSize(e.image.width/4);let n=t||this._allocateTarget();return this._cubeMapGenerator.fromTexture(e,this._getSourceTarget()),this._applyPMREM(n),n}_allocateTarget(){let e=this._cubeSize,t=ic(e,!1,!1),n=Math.log2(e)-Sc;for(let r=0;r<=n;r++)t.texture.mipmaps.push({width:e>>r,height:e>>r});return t.texture.name=`PMREM`,t.texture.isPMREMTexture=!0,t}_getSourceTarget(e=!1){let t=this._cubeSize,n=this._sourceTarget;return(n===null||n.width!==t||e&&n.depthBuffer===!1)&&(n!==null&&n.dispose(),this._sourceTarget=ic(t,!0,e)),this._sourceTarget}_applyPMREM(t){this._ggxMaterial===null&&(this._ggxMaterial=ac(`PMREMGGXConvolution`,{envMap:{value:null},roughness:{value:0},lodBias:{value:0}},`

		#define GGX_SAMPLES ${wc}u

		varying vec3 vWorldDirection;

		uniform samplerCube envMap;
		uniform float roughness;
		uniform float lodBias;

		#include <common>

		// Van der Corput radical inverse
		float radicalInverse_VdC( uint bits ) {

			bits = ( bits << 16u ) | ( bits >> 16u );
			bits = ( ( bits & 0x55555555u ) << 1u ) | ( ( bits & 0xAAAAAAAAu ) >> 1u );
			bits = ( ( bits & 0x33333333u ) << 2u ) | ( ( bits & 0xCCCCCCCCu ) >> 2u );
			bits = ( ( bits & 0x0F0F0F0Fu ) << 4u ) | ( ( bits & 0xF0F0F0F0u ) >> 4u );
			bits = ( ( bits & 0x00FF00FFu ) << 8u ) | ( ( bits & 0xFF00FF00u ) >> 8u );
			return float( bits ) * 2.3283064365386963e-10; // / 0x100000000

		}

		// Hammersley sequence
		vec2 hammersley( uint i, uint N ) {

			return vec2( float( i ) / float( N ), radicalInverse_VdC( i ) );

		}

		void main() {

			vec3 N = normalize( vWorldDirection );

			// For very low roughness, just sample the environment directly
			if ( roughness < 0.001 ) {

				gl_FragColor = vec4( textureLod( envMap, N, 0.0 ).rgb, 1.0 );
				return;

			}

			float alpha = roughness * roughness;
			float alpha2 = alpha * alpha;

			// Tangent space basis for VNDF sampling
			vec3 up = abs( N.z ) < 0.999 ? vec3( 0.0, 0.0, 1.0 ) : vec3( 1.0, 0.0, 0.0 );
			vec3 tangent = normalize( cross( up, N ) );
			vec3 bitangent = cross( N, tangent );

			vec3 prefilteredColor = vec3( 0.0 );
			float totalWeight = 0.0;

			for ( uint i = 0u; i < GGX_SAMPLES; i ++ ) {

				vec2 Xi = hammersley( i, GGX_SAMPLES );

				// With V = N, sample the reflected direction directly.
				float invQ = 1.0 / ( 1.0 - Xi.x + alpha2 * Xi.x );
				float NdotL = ( 1.0 - Xi.x - alpha2 * Xi.x ) * invQ;

				if ( NdotL > 0.0 ) {

					float phi = 2.0 * PI * Xi.y;
					float sinTheta = 2.0 * alpha * sqrt( Xi.x * ( 1.0 - Xi.x ) ) * invQ;
					vec3 L = N * NdotL + ( tangent * cos( phi ) + bitangent * sin( phi ) ) * sinTheta;

					// Match the source mip to the sample's solid angle. The terms
					// independent of the sample are precomputed in lodBias.
					float d = alpha2 * invQ;
					float lod = max( log2( d ) + lodBias, 0.0 );

					// Weight by NdotL for the split-sum approximation
					prefilteredColor += textureLod( envMap, L, lod ).rgb * NdotL;
					totalWeight += NdotL;

				}

			}

			gl_FragColor = vec4( prefilteredColor / totalWeight, 1.0 );

		}
	`),this._integrationMaterial=ac(`PMREMGGXIntegration`,{envMap:{value:null},roughness:{value:0},sourceLod:{value:0},sourceSize:{value:Tc}},`

		varying vec3 vWorldDirection;

		uniform samplerCube envMap;
		uniform float roughness;
		uniform float sourceLod;
		uniform int sourceSize;

		void main() {

			vec3 N = normalize( vWorldDirection );

			float alpha = roughness * roughness;
			float alpha2 = alpha * alpha;

			float texelSize = 2.0 / float( sourceSize );

			vec3 prefilteredColor = vec3( 0.0 );
			float totalWeight = 0.0;

			// Pair opposite texels: only the one in N's hemisphere contributes.
			for ( int face = 0; face < 3; face ++ ) {

				for ( int y = 0; y < sourceSize; y ++ ) {

					for ( int x = 0; x < sourceSize; x ++ ) {

						vec2 uv = ( vec2( x, y ) + 0.5 ) * texelSize - 1.0;
						vec3 texelDirection = face == 0 ? vec3( 1.0, uv ) : ( face == 1 ? vec3( uv.x, 1.0, uv.y ) : vec3( uv, 1.0 ) );

						float invDistance = inversesqrt( 1.0 + dot( uv, uv ) );
						float NdotL = dot( N, texelDirection );
						texelDirection *= NdotL < 0.0 ? - 1.0 : 1.0;
						NdotL = abs( NdotL ) * invDistance;

						// With V = N, NdotH squared is ( 1 + NdotL ) / 2. Common factors
						// in the GGX distribution and texel solid angle cancel when normalized.
						float d = 1.0 + alpha2 + ( alpha2 - 1.0 ) * NdotL;
						float weight = NdotL * invDistance * invDistance * invDistance / ( d * d );

						prefilteredColor += textureLod( envMap, texelDirection, sourceLod ).rgb * weight;
						totalWeight += weight;

					}

				}

			}

			gl_FragColor = vec4( prefilteredColor / totalWeight, 1.0 );

		}
	`));let n=this._cubeSize,r=t.texture.mipmaps.length-1,i=this._ggxMaterial.uniforms;i.envMap.value=this._sourceTarget.texture;let a=this._integrationMaterial.uniforms;a.envMap.value=this._sourceTarget.texture,a.sourceLod.value=Math.log2(n/Tc);for(let o=0;o<=r;o++){let s=e.lodToRoughness(o,r);if(o>r-Ec)a.roughness.value=s,this._cubeMapGenerator.render(t,o,this._integrationMaterial);else{let e=s>0?Math.log2(n)+.5*Math.log2(6/(wc*s**4))+.5:0;i.roughness.value=s,i.lodBias.value=e,this._cubeMapGenerator.render(t,o,this._ggxMaterial)}}}_blur(e,t){this._blurMaterial===null&&(this._blurMaterial=ac(`PMREMSphericalGaussianBlur`,{envMap:{value:null},sigma:{value:0}},`

		#define SAMPLES ${Cc}
		#define GOLDEN_ANGLE 2.39996322973

		varying vec3 vWorldDirection;

		uniform samplerCube envMap;
		uniform float sigma;

		#include <common>

		void main() {

			vec3 outputDirection = normalize( vWorldDirection );

			vec3 up = abs( outputDirection.z ) < 0.999 ? vec3( 0.0, 0.0, 1.0 ) : vec3( 1.0, 0.0, 0.0 );
			vec3 tangent = normalize( cross( up, outputDirection ) );
			vec3 bitangent = cross( outputDirection, tangent );

			// Truncate the kernel at three standard deviations or at the antipode.
			float thetaMax = min( 3.0 * sigma, PI );
			float truncation = 1.0 - exp( - 0.5 * thetaMax * thetaMax / ( sigma * sigma ) );

			vec3 accumColor = vec3( 0.0 );
			float accumWeight = 0.0;

			for ( int i = 0; i < SAMPLES; i ++ ) {

				// Stratified inverse-CDF sampling of the Gaussian, placed on a golden-angle spiral.
				float stratum = ( float( i ) + 0.5 ) / float( SAMPLES );
				float theta = sigma * sqrt( - 2.0 * log( 1.0 - stratum * truncation ) );
				float phi = float( i ) * GOLDEN_ANGLE;

				vec3 offset = cos( phi ) * tangent + sin( phi ) * bitangent;
				vec3 sampleDirection = cos( theta ) * outputDirection + sin( theta ) * offset;

				// Correct the planar sample density to solid angle.
				float weight = sin( theta ) / theta;

				accumColor += weight * textureLod( envMap, sampleDirection, 0.0 ).rgb;
				accumWeight += weight;

			}

			gl_FragColor = vec4( accumColor / accumWeight, 1.0 );

		}
	`));let n=this._blurMaterial,r=n.uniforms,i=this._sourceTarget;r.sigma.value=Math.min(t,Math.PI)/Math.SQRT2,r.envMap.value=i.texture,this._cubeMapGenerator.render(e,0,n),r.envMap.value=e.texture,this._cubeMapGenerator.render(i,0,n)}};function rl(e){let t=new WeakMap,n=new WeakMap,r=null;function i(e,t){return t===303?e.mapping=301:t===304&&(e.mapping=302),e}function a(e){let n=e.target;n.removeEventListener(`dispose`,a);let r=t.get(n);r!==void 0&&(t.delete(n),r.dispose())}function o(e){let t=e.target;t.removeEventListener(`dispose`,o);let r=n.get(t);r!==void 0&&(n.delete(t),r.dispose())}return{get:function(s,c=!1){return s==null?null:c?function(t){if(t&&t.isTexture&&t.isPMREMTexture!==!0){let i=t.mapping,a=i===303||i===304,s=i===301||i===302;if(a||s){let i=n.get(t),c=i===void 0?0:i.texture.pmremVersion;if(t.isRenderTargetTexture&&t.pmremVersion!==c)return r===null&&(r=new nl(e)),i=a?r.fromEquirectangular(t,i):r.fromCubemap(t,i),i.texture.pmremVersion=t.pmremVersion,n.set(t,i),i.texture;if(i!==void 0)return i.texture;{let c=t.image;return a&&c&&c.height>0||s&&c&&function(e){let t=0;for(let n=0;n<6;n++)e[n]!==void 0&&t++;return t===6}(c)?(r===null&&(r=new nl(e)),i=a?r.fromEquirectangular(t):r.fromCubemap(t),i.texture.pmremVersion=t.pmremVersion,n.set(t,i),t.addEventListener(`dispose`,o),i.texture):null}}}return t}(s):function(n){if(n&&n.isTexture){let r=n.mapping;if(r===303||r===304){if(t.has(n))return i(t.get(n).texture,n.mapping);{let r=n.image;if(r&&r.height>0){let o=new nc(r.height);return o.fromEquirectangularTexture(e,n),t.set(n,o),n.addEventListener(`dispose`,a),i(o.texture,n.mapping)}return null}}}return n}(s)},dispose:function(){t=new WeakMap,n=new WeakMap,r!==null&&(r.dispose(),r=null)}}}function il(e){let t={};function n(n){if(t[n]!==void 0)return t[n];let r=e.getExtension(n);return t[n]=r,r}return{has:function(e){return n(e)!==null},init:function(){n(`EXT_color_buffer_float`),n(`WEBGL_clip_cull_distance`),n(`OES_texture_float_linear`),n(`EXT_color_buffer_half_float`),n(`WEBGL_multisampled_render_to_texture`),n(`WEBGL_render_shared_exponent`)},get:function(e){let t=n(e);return t===null&&ui(`WebGLRenderer: `+e+` extension not supported.`),t}}}function al(e,t,n,r){let i={},a=new WeakMap,o=new FinalizationRegistry(e=>delete i[e]);function s(e){c(e.target)}function c(e){e.index!==null&&t.remove(e.index);for(let n in e.attributes)t.remove(e.attributes[n]);e.removeEventListener(`dispose`,s),delete i[e.id],o.unregister(e);let c=a.get(e);c&&(t.remove(c),a.delete(e)),r.releaseStatesOfGeometry(e),e.isInstancedBufferGeometry===!0&&delete e._maxInstanceCount,n.memory.geometries--}function l(e){let n=e.index,r=e.attributes.position,i=0;if(r===void 0)return;let o=n===null?r.count-1:n.count,s=new(r.count>=65535?ut:tt)(Math.ceil(o/3)*6,1),c=s.array;if(n!==null){let e=n.array;i=n.version;for(let t=0,n=0;t<o;t+=3){let r=e[t+0],i=e[t+1],a=e[t+2];c[n++]=r,c[n++]=i,c[n++]=i,c[n++]=a,c[n++]=a,c[n++]=r}}else{i=r.version;for(let e=0,t=0;e<o;e+=3){let n=e+0,r=e+1,i=e+2;c[t++]=n,c[t++]=r,c[t++]=r,c[t++]=i,c[t++]=i,c[t++]=n}}s.version=i;let l=a.get(e);l&&t.remove(l),a.set(e,s)}return{get:function(e,t){return i[t.id]===void 0&&(t.addEventListener(`dispose`,s),i[t.id]=new WeakRef(t),o.register(t,t.id,t),n.memory.geometries++),t},update:function(n){let r=n.attributes;for(let n in r)t.update(r[n],e.ARRAY_BUFFER)},getWireframeAttribute:function(e){let t=a.get(e);if(t){let n=e.index;n!==null&&t.version<n.version&&l(e)}else l(e);return a.get(e)},dispose:function(){for(let e in i){let t=i[e].deref();t!==void 0&&c(t)}}}}function ol(e,t,n){let r,i,a;this.setMode=function(e){r=e},this.setIndex=function(e){i=e.type,a=e.bytesPerElement},this.render=function(t,o){e.drawElements(r,o,i,t*a),n.update(o,r,1)},this.renderInstances=function(t,o,s){s!==0&&(e.drawElementsInstanced(r,o,i,t*a,s),n.update(o,r,s))},this.renderMultiDraw=function(e,a,o){if(o===0)return;t.get(`WEBGL_multi_draw`).multiDrawElementsWEBGL(r,a,0,i,e,0,o);let s=0;for(let e=0;e<o;e++)s+=a[e];n.update(s,r,1)}}function sl(e){let t={geometries:0,textures:0},n={frame:0,calls:0,triangles:0,points:0,lines:0};return{memory:t,render:n,programs:null,autoReset:!0,reset:function(){n.calls=0,n.triangles=0,n.points=0,n.lines=0},update:function(t,r,i){switch(n.calls++,r){case e.TRIANGLES:n.triangles+=t/3*i;break;case e.LINES:n.lines+=t/2*i;break;case e.LINE_STRIP:n.lines+=i*(t-1);break;case e.LINE_LOOP:n.lines+=i*t;break;case e.POINTS:n.points+=i*t;break;default:ni(`WebGLInfo: Unknown draw mode:`,r)}}}}function cl(e,t,n){let r=new WeakMap,i=new pt;return{update:function(a,o,s){let c=a.morphTargetInfluences,l=o.morphAttributes.position||o.morphAttributes.normal||o.morphAttributes.color,u=l===void 0?0:l.length,d=r.get(o);if(d===void 0||d.count!==u){d!==void 0&&d.texture.dispose();let e=o.morphAttributes.position!==void 0,n=o.morphAttributes.normal!==void 0,a=o.morphAttributes.color!==void 0,s=o.morphAttributes.position||[],c=o.morphAttributes.normal||[],l=o.morphAttributes.color||[],f=0;e===!0&&(f=1),n===!0&&(f=2),a===!0&&(f=3);let p=o.attributes.position.count*f,m=1;p>t.maxTextureSize&&(m=Math.ceil(p/t.maxTextureSize),p=t.maxTextureSize);let h=new Float32Array(p*m*4*u),g=new _t(h,p,m,u);g.type=fa,g.needsUpdate=!0;let _=f*4;for(let t=0;t<u;t++){let r=s[t],o=c[t],u=l[t],d=p*m*4*t;for(let t=0;t<r.count;t++){let s=t*_;e===!0&&(i.fromBufferAttribute(r,t),h[d+s+0]=i.x,h[d+s+1]=i.y,h[d+s+2]=i.z,h[d+s+3]=0),n===!0&&(i.fromBufferAttribute(o,t),h[d+s+4]=i.x,h[d+s+5]=i.y,h[d+s+6]=i.z,h[d+s+7]=0),a===!0&&(i.fromBufferAttribute(u,t),h[d+s+8]=i.x,h[d+s+9]=i.y,h[d+s+10]=i.z,h[d+s+11]=u.itemSize===4?i.w:1)}}function v(){g.dispose(),r.delete(o),o.removeEventListener(`dispose`,v)}d={count:u,texture:g,size:new gt(p,m)},r.set(o,d),o.addEventListener(`dispose`,v)}if(a.isInstancedMesh===!0&&a.morphTexture!==null)s.getUniforms().setValue(e,`morphTexture`,a.morphTexture,n);else{let t=0;for(let e=0;e<c.length;e++)t+=c[e];let n=o.morphTargetsRelative?1:1-t;s.getUniforms().setValue(e,`morphTargetBaseInfluence`,n),s.getUniforms().setValue(e,`morphTargetInfluences`,c)}s.getUniforms().setValue(e,`morphTargetsTexture`,d.texture,n),s.getUniforms().setValue(e,`morphTargetsTextureSize`,d.size)}}}function ll(e,t,n,r,i){let a=new WeakMap;function o(e){let t=e.target;t.removeEventListener(`dispose`,o),r.releaseStatesOfObject(t),n.remove(t.instanceMatrix),t.instanceColor!==null&&n.remove(t.instanceColor)}return{update:function(r){let s=i.render.frame,c=r.geometry,l=t.get(r,c);if(a.get(l)!==s&&(t.update(l),a.set(l,s)),r.isInstancedMesh&&(r.hasEventListener(`dispose`,o)===!1&&r.addEventListener(`dispose`,o),a.get(r)!==s&&(n.update(r.instanceMatrix,e.ARRAY_BUFFER),r.instanceColor!==null&&n.update(r.instanceColor,e.ARRAY_BUFFER),a.set(r,s))),r.isSkinnedMesh){let e=r.skeleton;a.get(e)!==s&&(e.update(),a.set(e,s))}return l},dispose:function(){a=new WeakMap}}}var ul={1:`LINEAR_TONE_MAPPING`,2:`REINHARD_TONE_MAPPING`,3:`CINEON_TONE_MAPPING`,4:`ACES_FILMIC_TONE_MAPPING`,6:`AGX_TONE_MAPPING`,7:`NEUTRAL_TONE_MAPPING`,5:`CUSTOM_TONE_MAPPING`};function dl(e,t,n,r,i,a){let o=new cr(t,n,{type:e,depthBuffer:i,stencilBuffer:a,samples:r?4:0,storeMultisampledDepthBuffer:!1,storeMultisampledStencilBuffer:!1,resolveDepthBuffer:!1,resolveStencilBuffer:!1}),s=null,c=null,l=null,u=new bt;u.setAttribute(`position`,new oo([-1,3,0,-1,-1,0,3,-1,0],3)),u.setAttribute(`uv`,new oo([0,2,0,0,2,0],2));let d=new vr({uniforms:{tDiffuse:{value:null}},vertexShader:`
			precision highp float;

			uniform mat4 modelViewMatrix;
			uniform mat4 projectionMatrix;

			attribute vec3 position;
			attribute vec2 uv;

			varying vec2 vUv;

			void main() {
				vUv = uv;
				gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
			}`,fragmentShader:`
			precision highp float;

			uniform sampler2D tDiffuse;

			varying vec2 vUv;

			#include <tonemapping_pars_fragment>
			#include <colorspace_pars_fragment>

			void main() {
				gl_FragColor = texture2D( tDiffuse, vUv );

				#ifdef LINEAR_TONE_MAPPING
					gl_FragColor.rgb = LinearToneMapping( gl_FragColor.rgb );
				#elif defined( REINHARD_TONE_MAPPING )
					gl_FragColor.rgb = ReinhardToneMapping( gl_FragColor.rgb );
				#elif defined( CINEON_TONE_MAPPING )
					gl_FragColor.rgb = CineonToneMapping( gl_FragColor.rgb );
				#elif defined( ACES_FILMIC_TONE_MAPPING )
					gl_FragColor.rgb = ACESFilmicToneMapping( gl_FragColor.rgb );
				#elif defined( AGX_TONE_MAPPING )
					gl_FragColor.rgb = AgXToneMapping( gl_FragColor.rgb );
				#elif defined( NEUTRAL_TONE_MAPPING )
					gl_FragColor.rgb = NeutralToneMapping( gl_FragColor.rgb );
				#elif defined( CUSTOM_TONE_MAPPING )
					gl_FragColor.rgb = CustomToneMapping( gl_FragColor.rgb );
				#endif

				#ifdef SRGB_TRANSFER
					gl_FragColor = sRGBTransferOETF( gl_FragColor );
				#endif
			}`,depthTest:!1,depthWrite:!1}),f=new hn(u,d),p=new he(-1,1,1,-1,0,1),m=null,h=null,g=!1,_,v=null,y=[],b=!1,x=performance.now();this.setSize=function(e,t){o.setSize(e,t),s!==null&&s.setSize(e,t),c!==null&&c.setSize(e,t);for(let n=0;n<y.length;n++){let r=y[n];r.setSize&&r.setSize(e,t)}},this.setEffects=function(e){y=e,b=y.length>0&&y[0].isRenderPass===!0;let t=o.width,n=o.height;y.length>0&&s===null&&(s=new cr(t,n,{type:ro,depthBuffer:!1,stencilBuffer:!1}),c=new cr(t,n,{type:ro,depthBuffer:!1,stencilBuffer:!1}));let r=i===!0&&y.some(e=>e.needsDepthTexture===!0);r!==(o.depthTexture!==null)&&(r===!0&&l===null&&(l=new lr(t,n),a===!0&&(l.format=rr,l.type=ye)),o.dispose(),o.depthTexture=r?l:null,o.resolveDepthBuffer=r,o.storeMultisampledDepthBuffer=r);for(let e=0;e<y.length;e++){let i=y[e];i.setSize&&i.setSize(t,n),r&&i.needsDepthTexture===!0&&i.setDepthTexture&&i.setDepthTexture(l)}},this.begin=function(e,t){if(g||e.toneMapping===0&&y.length===0)return!1;if(v=t,t!==null){let e=t.width,n=t.height;(o.width!==e||o.height!==n)&&this.setSize(e,n)}return b===!1&&e.setRenderTarget(o),_=e.toneMapping,e.toneMapping=0,!0},this.hasRenderPass=function(){return b},this.end=function(e){e.toneMapping=_,g=!0;let t=performance.now(),n=(t-x)/1e3;x=t;let r=o,i=s;for(let t=0;t<y.length;t++){let a=y[t];a.enabled!==!1&&(a.render(e,i,r,n),a.needsSwap!==!1&&(r=i,i=i===s?c:s))}if(m!==e.outputColorSpace||h!==e.toneMapping){m=e.outputColorSpace,h=e.toneMapping,d.defines={},yo.getTransfer(m)===`srgb`&&(d.defines.SRGB_TRANSFER=``);let t=ul[h];t&&(d.defines[t]=``),d.needsUpdate=!0}d.uniforms.tDiffuse.value=r.texture,e.setRenderTarget(v),e.render(f,p),v=null,g=!1},this.isCompositing=function(){return g},this.dispose=function(){o.dispose(),s!==null&&s.dispose(),c!==null&&c.dispose(),l!==null&&l.dispose(),u.dispose(),d.dispose()}}var fl=new Et,pl=new lr(1,1),ml=new Sn(1),hl=new _t,gl=new at,_l=new er,vl=[],yl=[],bl=new Float32Array(16),xl=new Float32Array(9),Sl=new Float32Array(4);function Cl(e,t,n){let r=e[0];if(r<=0||r>0)return e;let i=t*n,a=vl[i];if(a===void 0&&(a=new Float32Array(i),vl[i]=a),t!==0){r.toArray(a,0);for(let r=1,i=0;r!==t;++r)i+=n,e[r].toArray(a,i)}return a}function wl(e,t){if(e.length!==t.length)return!1;for(let n=0,r=e.length;n<r;n++)if(e[n]!==t[n])return!1;return!0}function Tl(e,t){for(let n=0,r=t.length;n<r;n++)e[n]=t[n]}function El(e,t){let n=yl[t];n===void 0&&(n=new Int32Array(t),yl[t]=n);for(let r=0;r!==t;++r)n[r]=e.allocateTextureUnit();return n}function eu(e,t){let n=this.cache;n[0]!==t&&(e.uniform1f(this.addr,t),n[0]=t)}function tu(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y)&&(e.uniform2f(this.addr,t.x,t.y),n[0]=t.x,n[1]=t.y);else{if(wl(n,t))return;e.uniform2fv(this.addr,t),Tl(n,t)}}function nu(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y||n[2]!==t.z)&&(e.uniform3f(this.addr,t.x,t.y,t.z),n[0]=t.x,n[1]=t.y,n[2]=t.z);else if(t.r!==void 0)(n[0]!==t.r||n[1]!==t.g||n[2]!==t.b)&&(e.uniform3f(this.addr,t.r,t.g,t.b),n[0]=t.r,n[1]=t.g,n[2]=t.b);else{if(wl(n,t))return;e.uniform3fv(this.addr,t),Tl(n,t)}}function ru(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y||n[2]!==t.z||n[3]!==t.w)&&(e.uniform4f(this.addr,t.x,t.y,t.z,t.w),n[0]=t.x,n[1]=t.y,n[2]=t.z,n[3]=t.w);else{if(wl(n,t))return;e.uniform4fv(this.addr,t),Tl(n,t)}}function iu(e,t){let n=this.cache,r=t.elements;if(r===void 0){if(wl(n,t))return;e.uniformMatrix2fv(this.addr,!1,t),Tl(n,t)}else{if(wl(n,r))return;Sl.set(r),e.uniformMatrix2fv(this.addr,!1,Sl),Tl(n,r)}}function au(e,t){let n=this.cache,r=t.elements;if(r===void 0){if(wl(n,t))return;e.uniformMatrix3fv(this.addr,!1,t),Tl(n,t)}else{if(wl(n,r))return;xl.set(r),e.uniformMatrix3fv(this.addr,!1,xl),Tl(n,r)}}function ou(e,t){let n=this.cache,r=t.elements;if(r===void 0){if(wl(n,t))return;e.uniformMatrix4fv(this.addr,!1,t),Tl(n,t)}else{if(wl(n,r))return;bl.set(r),e.uniformMatrix4fv(this.addr,!1,bl),Tl(n,r)}}function su(e,t){let n=this.cache;t=Number(t),n[0]!==t&&(e.uniform1i(this.addr,t),n[0]=t)}function cu(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y)&&(e.uniform2i(this.addr,t.x,t.y),n[0]=t.x,n[1]=t.y);else{if(wl(n,t))return;e.uniform2iv(this.addr,t),Tl(n,t)}}function lu(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y||n[2]!==t.z)&&(e.uniform3i(this.addr,t.x,t.y,t.z),n[0]=t.x,n[1]=t.y,n[2]=t.z);else{if(wl(n,t))return;e.uniform3iv(this.addr,t),Tl(n,t)}}function uu(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y||n[2]!==t.z||n[3]!==t.w)&&(e.uniform4i(this.addr,t.x,t.y,t.z,t.w),n[0]=t.x,n[1]=t.y,n[2]=t.z,n[3]=t.w);else{if(wl(n,t))return;e.uniform4iv(this.addr,t),Tl(n,t)}}function du(e,t){let n=this.cache;n[0]!==t&&(e.uniform1ui(this.addr,t),n[0]=t)}function fu(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y)&&(e.uniform2ui(this.addr,t.x,t.y),n[0]=t.x,n[1]=t.y);else{if(wl(n,t))return;e.uniform2uiv(this.addr,t),Tl(n,t)}}function pu(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y||n[2]!==t.z)&&(e.uniform3ui(this.addr,t.x,t.y,t.z),n[0]=t.x,n[1]=t.y,n[2]=t.z);else{if(wl(n,t))return;e.uniform3uiv(this.addr,t),Tl(n,t)}}function mu(e,t){let n=this.cache;if(t.x!==void 0)(n[0]!==t.x||n[1]!==t.y||n[2]!==t.z||n[3]!==t.w)&&(e.uniform4ui(this.addr,t.x,t.y,t.z,t.w),n[0]=t.x,n[1]=t.y,n[2]=t.z,n[3]=t.w);else{if(wl(n,t))return;e.uniform4uiv(this.addr,t),Tl(n,t)}}function hu(e){return e.version===0&&(e.compareFunction=519,e.needsUpdate=!0),e}function gu(e,t,n){let r=this.cache,i=n.allocateTextureUnit(),a;r[0]!==i&&(e.uniform1i(this.addr,i),r[0]=i),a=this.type===e.SAMPLER_2D_SHADOW?hu(pl):fl,n.setTexture2D(t||a,i)}function _u(e,t,n){let r=this.cache,i=n.allocateTextureUnit();r[0]!==i&&(e.uniform1i(this.addr,i),r[0]=i),n.setTexture3D(t||gl,i)}function vu(e,t,n){let r=this.cache,i=n.allocateTextureUnit(),a;r[0]!==i&&(e.uniform1i(this.addr,i),r[0]=i),a=this.type===e.SAMPLER_CUBE_SHADOW?hu(ml):_l,n.setTextureCube(t||a,i)}function yu(e,t,n){let r=this.cache,i=n.allocateTextureUnit();r[0]!==i&&(e.uniform1i(this.addr,i),r[0]=i),n.setTexture2DArray(t||hl,i)}function bu(e,t){e.uniform1fv(this.addr,t)}function xu(e,t){let n=Cl(t,this.size,2);e.uniform2fv(this.addr,n)}function Su(e,t){let n=Cl(t,this.size,3);e.uniform3fv(this.addr,n)}function Cu(e,t){let n=Cl(t,this.size,4);e.uniform4fv(this.addr,n)}function wu(e,t){let n=Cl(t,this.size,4);e.uniformMatrix2fv(this.addr,!1,n)}function Tu(e,t){let n=Cl(t,this.size,9);e.uniformMatrix3fv(this.addr,!1,n)}function Eu(e,t){let n=Cl(t,this.size,16);e.uniformMatrix4fv(this.addr,!1,n)}function ed(e,t){e.uniform1iv(this.addr,t)}function td(e,t){e.uniform2iv(this.addr,t)}function nd(e,t){e.uniform3iv(this.addr,t)}function rd(e,t){e.uniform4iv(this.addr,t)}function id(e,t){e.uniform1uiv(this.addr,t)}function ad(e,t){e.uniform2uiv(this.addr,t)}function od(e,t){e.uniform3uiv(this.addr,t)}function sd(e,t){e.uniform4uiv(this.addr,t)}function cd(e,t,n){let r=this.cache,i=t.length,a=El(n,i),o;wl(r,a)||(e.uniform1iv(this.addr,a),Tl(r,a)),o=this.type===e.SAMPLER_2D_SHADOW?hu(pl):fl;for(let e=0;e!==i;++e)n.setTexture2D(t[e]||o,a[e])}function ld(e,t,n){let r=this.cache,i=t.length,a=El(n,i);wl(r,a)||(e.uniform1iv(this.addr,a),Tl(r,a));for(let e=0;e!==i;++e)n.setTexture3D(t[e]||gl,a[e])}function ud(e,t,n){let r=this.cache,i=t.length,a=El(n,i),o;wl(r,a)||(e.uniform1iv(this.addr,a),Tl(r,a)),o=this.type===e.SAMPLER_CUBE_SHADOW?hu(ml):_l;for(let e=0;e!==i;++e)n.setTextureCube(t[e]||o,a[e])}function dd(e,t,n){let r=this.cache,i=t.length,a=El(n,i);wl(r,a)||(e.uniform1iv(this.addr,a),Tl(r,a));for(let e=0;e!==i;++e)n.setTexture2DArray(t[e]||hl,a[e])}var fd=class{constructor(e,t,n){this.id=e,this.addr=n,this.cache=[],this.type=t.type,this.setValue=function(e){switch(e){case 5126:return eu;case 35664:return tu;case 35665:return nu;case 35666:return ru;case 35674:return iu;case 35675:return au;case 35676:return ou;case 5124:case 35670:return su;case 35667:case 35671:return cu;case 35668:case 35672:return lu;case 35669:case 35673:return uu;case 5125:return du;case 36294:return fu;case 36295:return pu;case 36296:return mu;case 35678:case 36198:case 36298:case 36306:case 35682:return gu;case 35679:case 36299:case 36307:return _u;case 35680:case 36300:case 36308:case 36293:return vu;case 36289:case 36303:case 36311:case 36292:return yu}}(t.type)}},pd=class{constructor(e,t,n){this.id=e,this.addr=n,this.cache=[],this.type=t.type,this.size=t.size,this.setValue=function(e){switch(e){case 5126:return bu;case 35664:return xu;case 35665:return Su;case 35666:return Cu;case 35674:return wu;case 35675:return Tu;case 35676:return Eu;case 5124:case 35670:return ed;case 35667:case 35671:return td;case 35668:case 35672:return nd;case 35669:case 35673:return rd;case 5125:return id;case 36294:return ad;case 36295:return od;case 36296:return sd;case 35678:case 36198:case 36298:case 36306:case 35682:return cd;case 35679:case 36299:case 36307:return ld;case 35680:case 36300:case 36308:case 36293:return ud;case 36289:case 36303:case 36311:case 36292:return dd}}(t.type)}},md=class{constructor(e){this.id=e,this.seq=[],this.map={}}setValue(e,t,n){let r=this.seq;for(let i=0,a=r.length;i!==a;++i){let a=r[i];a.setValue(e,t[a.id],n)}}},hd=/(\w+)(\])?(\[|\.)?/g;function gd(e,t){e.seq.push(t),e.map[t.id]=t}function _d(e,t,n){let r=e.name,i=r.length;for(hd.lastIndex=0;;){let a=hd.exec(r),o=hd.lastIndex,s=a[1],c=a[2]===`]`,l=a[3];if(c&&(s|=0),l===void 0||l===`[`&&o+2===i){gd(n,l===void 0?new fd(s,e,t):new pd(s,e,t));break}{let e=n.map[s];e===void 0&&(e=new md(s),gd(n,e)),n=e}}}var vd=class{constructor(e,t){this.seq=[],this.map={};let n=e.getProgramParameter(t,e.ACTIVE_UNIFORMS);for(let r=0;r<n;++r){let n=e.getActiveUniform(t,r);_d(n,e.getUniformLocation(t,n.name),this)}let r=[],i=[];for(let t of this.seq)t.type===e.SAMPLER_2D_SHADOW||t.type===e.SAMPLER_CUBE_SHADOW||t.type===e.SAMPLER_2D_ARRAY_SHADOW?r.push(t):i.push(t);r.length>0&&(this.seq=r.concat(i))}setValue(e,t,n,r){let i=this.map[t];i!==void 0&&i.setValue(e,n,r)}setOptional(e,t,n){let r=t[n];r!==void 0&&this.setValue(e,n,r)}static upload(e,t,n,r){for(let i=0,a=t.length;i!==a;++i){let a=t[i],o=n[a.id];o.needsUpdate!==!1&&a.setValue(e,o.value,r)}}static seqWithValue(e,t){let n=[];for(let r=0,i=e.length;r!==i;++r){let i=e[r];i.id in t&&n.push(i)}return n}};function yd(e,t,n){let r=e.createShader(t);return e.shaderSource(r,n),e.compileShader(r),r}var bd=37297,xd=0,Sd=new bn;function Cd(e,t,n){let r=e.getShaderParameter(t,e.COMPILE_STATUS),i=(e.getShaderInfoLog(t)||``).trim();if(r&&i===``)return``;let a=/ERROR: 0:(\d+)/.exec(i);if(a){let r=parseInt(a[1]);return n.toUpperCase()+`

`+i+`

`+function(e,t){let n=e.split(`
`),r=[],i=Math.max(t-6,0),a=Math.min(t+6,n.length);for(let e=i;e<a;e++){let i=e+1;r.push(`${i===t?`>`:` `} ${i}: ${n[e]}`)}return r.join(`
`)}(e.getShaderSource(t),r)}return i}var wd={1:`Linear`,2:`Reinhard`,3:`Cineon`,4:`ACESFilmic`,6:`AgX`,7:`Neutral`,5:`Custom`},Td=new Ca;function Ed(e){return e!==``}function ef(e,t){let n=t.numSpotLightShadows+t.numSpotLightMaps-t.numSpotLightShadowsWithMaps;return e.replace(/NUM_SUN_LIGHTS/g,t.numSunLights).replace(/NUM_DIR_LIGHTS/g,t.numDirLights).replace(/NUM_SPOT_LIGHTS/g,t.numSpotLights).replace(/NUM_SPOT_LIGHT_MAPS/g,t.numSpotLightMaps).replace(/NUM_SPOT_LIGHT_COORDS/g,n).replace(/NUM_RECT_AREA_LIGHTS/g,t.numRectAreaLights).replace(/NUM_POINT_LIGHTS/g,t.numPointLights).replace(/NUM_HEMI_LIGHTS/g,t.numHemiLights).replace(/NUM_SUN_LIGHT_SHADOWS/g,t.numSunLightShadows).replace(/NUM_DIR_LIGHT_SHADOWS/g,t.numDirLightShadows).replace(/NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS/g,t.numSpotLightShadowsWithMaps).replace(/NUM_SPOT_LIGHT_SHADOWS/g,t.numSpotLightShadows).replace(/NUM_POINT_LIGHT_SHADOWS/g,t.numPointLightShadows).replace(/NUM_LIGHT_PROBE_GRIDS/g,t.numLightProbeGrids)}function tf(e,t){return e.replace(/NUM_CLIPPING_PLANES/g,t.numClippingPlanes).replace(/UNION_CLIPPING_PLANES/g,t.numClippingPlanes-t.numClipIntersection)}var nf=/^[ \t]*#include +<([\w\d./]+)>/gm;function rf(e){return e.replace(nf,af)}function af(e,t){let n=Y[t];if(n===void 0)throw Error(`THREE.WebGLProgram: Can not resolve #include <`+t+`>`);return rf(n)}var of=/#pragma unroll_loop_start\s+for\s*\(\s*int\s+i\s*=\s*(\d+)\s*;\s*i\s*<\s*(\d+)\s*;\s*i\s*\+\+\s*\)\s*{([\s\S]+?)}\s+#pragma unroll_loop_end/g;function sf(e){return e.replace(of,cf)}function cf(e,t,n,r){let i=``;for(let e=parseInt(t);e<parseInt(n);e++)i+=r.replace(/\[\s*i\s*\]/g,`[ `+e+` ]`).replace(/UNROLLED_LOOP_INDEX/g,e);return i}function lf(e){let t=`precision ${e.precision} float;
	precision ${e.precision} int;
	precision ${e.precision} sampler2D;
	precision ${e.precision} samplerCube;
	precision ${e.precision} sampler3D;
	precision ${e.precision} sampler2DArray;
	precision ${e.precision} sampler2DShadow;
	precision ${e.precision} samplerCubeShadow;
	precision ${e.precision} sampler2DArrayShadow;
	precision ${e.precision} isampler2D;
	precision ${e.precision} isampler3D;
	precision ${e.precision} isamplerCube;
	precision ${e.precision} isampler2DArray;
	precision ${e.precision} usampler2D;
	precision ${e.precision} usampler3D;
	precision ${e.precision} usamplerCube;
	precision ${e.precision} usampler2DArray;
	`;return e.precision===`highp`?t+=`
#define HIGH_PRECISION`:e.precision===`mediump`?t+=`
#define MEDIUM_PRECISION`:e.precision===`lowp`&&(t+=`
#define LOW_PRECISION`),t}var uf={1:`SHADOWMAP_TYPE_PCF`,3:`SHADOWMAP_TYPE_VSM`},df={302:`ENVMAP_MODE_REFRACTION`},ff={0:`ENVMAP_BLENDING_MULTIPLY`,1:`ENVMAP_BLENDING_MIX`,2:`ENVMAP_BLENDING_ADD`};function pf(e,t,n,r){let i=e.getContext(),a=n.defines,o=n.vertexShader,s=n.fragmentShader,c=function(e){return uf[e.shadowMapType]||`SHADOWMAP_TYPE_BASIC`}(n),l=n.envMapPMREM===!0?`ENVMAP_TYPE_PMREM`:`ENVMAP_TYPE_CUBE`,u=n.envMap===!1?`ENVMAP_MODE_REFLECTION`:df[n.envMapMode]||`ENVMAP_MODE_REFLECTION`,d=n.envMap===!1?`ENVMAP_BLENDING_NONE`:ff[n.combine]||`ENVMAP_BLENDING_NONE`,f=[n.extensionClipCullDistance?`#extension GL_ANGLE_clip_cull_distance : require`:``,n.extensionMultiDraw?`#extension GL_ANGLE_multi_draw : require`:``].filter(Ed).join(`
`),p=function(e){let t=[];for(let n in e){let r=e[n];r!==!1&&t.push(`#define `+n+` `+r)}return t.join(`
`)}(a),m=i.createProgram(),h,g,_=n.glslVersion?`#version `+n.glslVersion+`
`:``;n.isRawShaderMaterial?((h=[`#define SHADER_TYPE `+n.shaderType,`#define SHADER_NAME `+n.shaderName,p].filter(Ed).join(`
`)).length>0&&(h+=`
`),(g=[`#define SHADER_TYPE `+n.shaderType,`#define SHADER_NAME `+n.shaderName,p].filter(Ed).join(`
`)).length>0&&(g+=`
`)):(h=[lf(n),`#define SHADER_TYPE `+n.shaderType,`#define SHADER_NAME `+n.shaderName,p,n.extensionClipCullDistance?`#define USE_CLIP_DISTANCE`:``,n.batching?`#define USE_BATCHING`:``,n.batchingColor?`#define USE_BATCHING_COLOR`:``,n.instancing?`#define USE_INSTANCING`:``,n.instancingColor?`#define USE_INSTANCING_COLOR`:``,n.instancingMorph?`#define USE_INSTANCING_MORPH`:``,n.useFog&&n.fog?`#define USE_FOG`:``,n.useFog&&n.fogExp2?`#define FOG_EXP2`:``,n.map?`#define USE_MAP`:``,n.envMap?`#define USE_ENVMAP`:``,n.envMap?`#define `+u:``,n.lightMap?`#define USE_LIGHTMAP`:``,n.aoMap?`#define USE_AOMAP`:``,n.bumpMap?`#define USE_BUMPMAP`:``,n.normalMap?`#define USE_NORMALMAP`:``,n.normalMapObjectSpace?`#define USE_NORMALMAP_OBJECTSPACE`:``,n.normalMapTangentSpace?`#define USE_NORMALMAP_TANGENTSPACE`:``,n.displacementMap?`#define USE_DISPLACEMENTMAP`:``,n.emissiveMap?`#define USE_EMISSIVEMAP`:``,n.anisotropy?`#define USE_ANISOTROPY`:``,n.anisotropyMap?`#define USE_ANISOTROPYMAP`:``,n.clearcoatMap?`#define USE_CLEARCOATMAP`:``,n.clearcoatRoughnessMap?`#define USE_CLEARCOAT_ROUGHNESSMAP`:``,n.clearcoatNormalMap?`#define USE_CLEARCOAT_NORMALMAP`:``,n.diffuseRoughnessMap?`#define USE_DIFFUSE_ROUGHNESSMAP`:``,n.iridescenceMap?`#define USE_IRIDESCENCEMAP`:``,n.iridescenceThicknessMap?`#define USE_IRIDESCENCE_THICKNESSMAP`:``,n.specularMap?`#define USE_SPECULARMAP`:``,n.specularColorMap?`#define USE_SPECULAR_COLORMAP`:``,n.specularIntensityMap?`#define USE_SPECULAR_INTENSITYMAP`:``,n.roughnessMap?`#define USE_ROUGHNESSMAP`:``,n.metalnessMap?`#define USE_METALNESSMAP`:``,n.alphaMap?`#define USE_ALPHAMAP`:``,n.alphaHash?`#define USE_ALPHAHASH`:``,n.transmission?`#define USE_TRANSMISSION`:``,n.transmissionMap?`#define USE_TRANSMISSIONMAP`:``,n.thicknessMap?`#define USE_THICKNESSMAP`:``,n.sheenColorMap?`#define USE_SHEEN_COLORMAP`:``,n.sheenRoughnessMap?`#define USE_SHEEN_ROUGHNESSMAP`:``,n.mapUv?`#define MAP_UV `+n.mapUv:``,n.alphaMapUv?`#define ALPHAMAP_UV `+n.alphaMapUv:``,n.lightMapUv?`#define LIGHTMAP_UV `+n.lightMapUv:``,n.aoMapUv?`#define AOMAP_UV `+n.aoMapUv:``,n.emissiveMapUv?`#define EMISSIVEMAP_UV `+n.emissiveMapUv:``,n.bumpMapUv?`#define BUMPMAP_UV `+n.bumpMapUv:``,n.normalMapUv?`#define NORMALMAP_UV `+n.normalMapUv:``,n.displacementMapUv?`#define DISPLACEMENTMAP_UV `+n.displacementMapUv:``,n.metalnessMapUv?`#define METALNESSMAP_UV `+n.metalnessMapUv:``,n.roughnessMapUv?`#define ROUGHNESSMAP_UV `+n.roughnessMapUv:``,n.anisotropyMapUv?`#define ANISOTROPYMAP_UV `+n.anisotropyMapUv:``,n.clearcoatMapUv?`#define CLEARCOATMAP_UV `+n.clearcoatMapUv:``,n.clearcoatNormalMapUv?`#define CLEARCOAT_NORMALMAP_UV `+n.clearcoatNormalMapUv:``,n.clearcoatRoughnessMapUv?`#define CLEARCOAT_ROUGHNESSMAP_UV `+n.clearcoatRoughnessMapUv:``,n.diffuseRoughnessMapUv?`#define DIFFUSE_ROUGHNESSMAP_UV `+n.diffuseRoughnessMapUv:``,n.iridescenceMapUv?`#define IRIDESCENCEMAP_UV `+n.iridescenceMapUv:``,n.iridescenceThicknessMapUv?`#define IRIDESCENCE_THICKNESSMAP_UV `+n.iridescenceThicknessMapUv:``,n.sheenColorMapUv?`#define SHEEN_COLORMAP_UV `+n.sheenColorMapUv:``,n.sheenRoughnessMapUv?`#define SHEEN_ROUGHNESSMAP_UV `+n.sheenRoughnessMapUv:``,n.specularMapUv?`#define SPECULARMAP_UV `+n.specularMapUv:``,n.specularColorMapUv?`#define SPECULAR_COLORMAP_UV `+n.specularColorMapUv:``,n.specularIntensityMapUv?`#define SPECULAR_INTENSITYMAP_UV `+n.specularIntensityMapUv:``,n.transmissionMapUv?`#define TRANSMISSIONMAP_UV `+n.transmissionMapUv:``,n.thicknessMapUv?`#define THICKNESSMAP_UV `+n.thicknessMapUv:``,n.vertexTangents&&n.flatShading===!1?`#define USE_TANGENT`:``,n.vertexNormals?`#define HAS_NORMAL`:``,n.vertexColors?`#define USE_COLOR`:``,n.vertexAlphas?`#define USE_COLOR_ALPHA`:``,n.vertexUv1s?`#define USE_UV1`:``,n.vertexUv2s?`#define USE_UV2`:``,n.vertexUv3s?`#define USE_UV3`:``,n.pointsUvs?`#define USE_POINTS_UV`:``,n.flatShading?`#define FLAT_SHADED`:``,n.skinning?`#define USE_SKINNING`:``,n.morphTargets?`#define USE_MORPHTARGETS`:``,n.morphNormals&&n.flatShading===!1?`#define USE_MORPHNORMALS`:``,n.morphColors?`#define USE_MORPHCOLORS`:``,n.morphTargetsCount>0?`#define MORPHTARGETS_TEXTURE_STRIDE `+n.morphTextureStride:``,n.morphTargetsCount>0?`#define MORPHTARGETS_COUNT `+n.morphTargetsCount:``,n.doubleSided?`#define DOUBLE_SIDED`:``,n.flipSided?`#define FLIP_SIDED`:``,n.shadowMapEnabled?`#define USE_SHADOWMAP`:``,n.shadowMapEnabled?`#define `+c:``,n.sizeAttenuation?`#define USE_SIZEATTENUATION`:``,n.logarithmicDepthBuffer?`#define USE_LOGARITHMIC_DEPTH_BUFFER`:``,n.reversedDepthBuffer?`#define USE_REVERSED_DEPTH_BUFFER`:``,`uniform mat4 modelMatrix;`,`uniform mat4 modelViewMatrix;`,`uniform mat4 projectionMatrix;`,`uniform mat4 viewMatrix;`,`uniform mat3 normalMatrix;`,`uniform vec3 cameraPosition;`,`uniform bool isOrthographic;`,`#ifdef USE_INSTANCING`,`	attribute mat4 instanceMatrix;`,`#endif`,`#ifdef USE_INSTANCING_COLOR`,`	attribute vec3 instanceColor;`,`#endif`,`#ifdef USE_INSTANCING_MORPH`,`	uniform sampler2D morphTexture;`,`#endif`,`attribute vec3 position;`,`attribute vec3 normal;`,`attribute vec2 uv;`,`#ifdef USE_UV1`,`	attribute vec2 uv1;`,`#endif`,`#ifdef USE_UV2`,`	attribute vec2 uv2;`,`#endif`,`#ifdef USE_UV3`,`	attribute vec2 uv3;`,`#endif`,`#ifdef USE_TANGENT`,`	attribute vec4 tangent;`,`#endif`,`#if defined( USE_COLOR_ALPHA )`,`	attribute vec4 color;`,`#elif defined( USE_COLOR )`,`	attribute vec3 color;`,`#endif`,`#ifdef USE_SKINNING`,`	attribute vec4 skinIndex;`,`	attribute vec4 skinWeight;`,`#endif`,`
`].filter(Ed).join(`
`),g=[lf(n),`#define SHADER_TYPE `+n.shaderType,`#define SHADER_NAME `+n.shaderName,p,n.useFog&&n.fog?`#define USE_FOG`:``,n.useFog&&n.fogExp2?`#define FOG_EXP2`:``,n.alphaToCoverage?`#define ALPHA_TO_COVERAGE`:``,n.map?`#define USE_MAP`:``,n.matcap?`#define USE_MATCAP`:``,n.envMap?`#define USE_ENVMAP`:``,n.envMap?`#define `+l:``,n.envMap?`#define `+u:``,n.envMap?`#define `+d:``,n.envMapPMREM?`#define ENVMAP_MAX_LOD `+n.envMapMaxLod+`.0`:``,n.envMapPMREM?`#define ENVMAP_SIZE `+n.envMapSize+`.0`:``,n.lightMap?`#define USE_LIGHTMAP`:``,n.aoMap?`#define USE_AOMAP`:``,n.bumpMap?`#define USE_BUMPMAP`:``,n.normalMap?`#define USE_NORMALMAP`:``,n.normalMapObjectSpace?`#define USE_NORMALMAP_OBJECTSPACE`:``,n.normalMapTangentSpace?`#define USE_NORMALMAP_TANGENTSPACE`:``,n.packedNormalMap?`#define USE_PACKED_NORMALMAP`:``,n.emissiveMap?`#define USE_EMISSIVEMAP`:``,n.anisotropy?`#define USE_ANISOTROPY`:``,n.anisotropyMap?`#define USE_ANISOTROPYMAP`:``,n.clearcoat?`#define USE_CLEARCOAT`:``,n.clearcoatMap?`#define USE_CLEARCOATMAP`:``,n.clearcoatRoughnessMap?`#define USE_CLEARCOAT_ROUGHNESSMAP`:``,n.clearcoatNormalMap?`#define USE_CLEARCOAT_NORMALMAP`:``,n.diffuseRoughness?`#define USE_DIFFUSE_ROUGHNESS`:``,n.diffuseRoughnessMap?`#define USE_DIFFUSE_ROUGHNESSMAP`:``,n.dispersion?`#define USE_DISPERSION`:``,n.retroreflection?`#define USE_RETROREFLECTION`:``,n.iridescence?`#define USE_IRIDESCENCE`:``,n.iridescenceMap?`#define USE_IRIDESCENCEMAP`:``,n.iridescenceThicknessMap?`#define USE_IRIDESCENCE_THICKNESSMAP`:``,n.specularMap?`#define USE_SPECULARMAP`:``,n.specularColorMap?`#define USE_SPECULAR_COLORMAP`:``,n.specularIntensityMap?`#define USE_SPECULAR_INTENSITYMAP`:``,n.roughnessMap?`#define USE_ROUGHNESSMAP`:``,n.metalnessMap?`#define USE_METALNESSMAP`:``,n.alphaMap?`#define USE_ALPHAMAP`:``,n.alphaTest?`#define USE_ALPHATEST`:``,n.alphaHash?`#define USE_ALPHAHASH`:``,n.sheen?`#define USE_SHEEN`:``,n.sheenColorMap?`#define USE_SHEEN_COLORMAP`:``,n.sheenRoughnessMap?`#define USE_SHEEN_ROUGHNESSMAP`:``,n.transmission?`#define USE_TRANSMISSION`:``,n.transmissionMap?`#define USE_TRANSMISSIONMAP`:``,n.thicknessMap?`#define USE_THICKNESSMAP`:``,n.vertexTangents&&n.flatShading===!1?`#define USE_TANGENT`:``,n.vertexColors||n.instancingColor?`#define USE_COLOR`:``,n.vertexAlphas||n.batchingColor?`#define USE_COLOR_ALPHA`:``,n.vertexUv1s?`#define USE_UV1`:``,n.vertexUv2s?`#define USE_UV2`:``,n.vertexUv3s?`#define USE_UV3`:``,n.pointsUvs?`#define USE_POINTS_UV`:``,n.gradientMap?`#define USE_GRADIENTMAP`:``,n.flatShading?`#define FLAT_SHADED`:``,n.doubleSided?`#define DOUBLE_SIDED`:``,n.flipSided?`#define FLIP_SIDED`:``,n.shadowMapEnabled?`#define USE_SHADOWMAP`:``,n.shadowMapEnabled?`#define `+c:``,n.premultipliedAlpha?`#define PREMULTIPLIED_ALPHA`:``,n.decodeVideoTexture?`#define DECODE_VIDEO_TEXTURE`:``,n.decodeVideoTextureEmissive?`#define DECODE_VIDEO_TEXTURE_EMISSIVE`:``,n.logarithmicDepthBuffer?`#define USE_LOGARITHMIC_DEPTH_BUFFER`:``,n.reversedDepthBuffer?`#define USE_REVERSED_DEPTH_BUFFER`:``,`uniform mat4 viewMatrix;`,`uniform vec3 cameraPosition;`,`uniform bool isOrthographic;`,n.toneMapping===0?``:`#define TONE_MAPPING`,n.toneMapping===0?``:Y.tonemapping_pars_fragment,n.toneMapping===0?``:function(e,t){let n=wd[t];return n===void 0?(li(`WebGLProgram: Unsupported toneMapping:`,t),`vec3 toneMapping( vec3 color ) { return LinearToneMapping( color ); }`):`vec3 toneMapping( vec3 color ) { return `+n+`ToneMapping( color ); }`}(`toneMapping`,n.toneMapping),n.dithering?`#define DITHERING`:``,n.opaque?`#define OPAQUE`:``,Y.colorspace_pars_fragment,function(e,t){let n=function(e){yo._getMatrix(Sd,yo.workingColorSpace,e);let t=`mat3( ${Sd.elements.map(e=>e.toFixed(4))} )`;switch(yo.getTransfer(e)){case vn:return[t,`LinearTransferOETF`];case nn:return[t,`sRGBTransferOETF`];default:return li(`WebGLProgram: Unsupported color space: `,e),[t,`LinearTransferOETF`]}}(t);return[`vec4 ${e}( vec4 value ) {`,`	return ${n[1]}( vec4( ${n[0]} * value.rgb, value.a ) );`,`}`].join(`
`)}(`linearToOutputTexel`,n.outputColorSpace),(yo.getLuminanceCoefficients(Td),[`float luminance( const in vec3 rgb ) {`,`	const vec3 weights = vec3( ${Td.x.toFixed(4)}, ${Td.y.toFixed(4)}, ${Td.z.toFixed(4)} );`,`	return dot( weights, rgb );`,`}`].join(`
`)),n.useDepthPacking?`#define DEPTH_PACKING `+n.depthPacking:``,`
`].filter(Ed).join(`
`)),o=rf(o),o=ef(o,n),o=tf(o,n),s=rf(s),s=ef(s,n),s=tf(s,n),o=sf(o),s=sf(s),n.isRawShaderMaterial!==!0&&(_=`#version 300 es
`,h=[f,`#define attribute in`,`#define varying out`,`#define texture2D texture`].join(`
`)+`
`+h,g=[`#define varying in`,n.glslVersion===`300 es`?``:`layout(location = 0) out highp vec4 pc_fragColor;`,n.glslVersion===`300 es`?``:`#define gl_FragColor pc_fragColor`,`#define gl_FragDepthEXT gl_FragDepth`,`#define texture2D texture`,`#define textureCube texture`,`#define texture2DProj textureProj`,`#define texture2DLodEXT textureLod`,`#define texture2DProjLodEXT textureProjLod`,`#define textureCubeLodEXT textureLod`,`#define texture2DGradEXT textureGrad`,`#define texture2DProjGradEXT textureProjGrad`,`#define textureCubeGradEXT textureGrad`].join(`
`)+`
`+g);let v=_+h+o,y=_+g+s,b=yd(i,i.VERTEX_SHADER,v),x=yd(i,i.FRAGMENT_SHADER,y);i.attachShader(m,b),i.attachShader(m,x),n.index0AttributeName===void 0?n.hasPositionAttribute===!0&&i.bindAttribLocation(m,0,`position`):i.bindAttribLocation(m,0,n.index0AttributeName),i.linkProgram(m);function S(t){if(e.debug.checkShaderErrors){let n=i.getProgramInfoLog(m)||``,r=i.getShaderInfoLog(b)||``,a=i.getShaderInfoLog(x)||``,o=n.trim(),s=r.trim(),c=a.trim(),l=!0,u=!0;if(i.getProgramParameter(m,i.LINK_STATUS)===!1){if(l=!1,typeof e.debug.onShaderError==`function`)e.debug.onShaderError(i,m,b,x);else{let e=Cd(i,b,`vertex`),n=Cd(i,x,`fragment`);ni(`WebGLProgram: Shader Error `+i.getError()+` - VALIDATE_STATUS `+i.getProgramParameter(m,i.VALIDATE_STATUS)+`

Material Name: `+t.name+`
Material Type: `+t.type+`

Program Info Log: `+o+`
`+e+`
`+n)}}else o===``?(s===``||c===``)&&(u=!1):li(`WebGLProgram: Program Info Log:`,o);u&&(t.diagnostics={runnable:l,programLog:o,vertexShader:{log:s,prefix:h},fragmentShader:{log:c,prefix:g}})}i.deleteShader(b),i.deleteShader(x),C=new vd(i,m),w=function(e,t){let n={},r=e.getProgramParameter(t,e.ACTIVE_ATTRIBUTES);for(let i=0;i<r;i++){let r=e.getActiveAttrib(t,i),a=r.name,o=1;r.type===e.FLOAT_MAT2&&(o=2),r.type===e.FLOAT_MAT3&&(o=3),r.type===e.FLOAT_MAT4&&(o=4),n[a]={type:r.type,location:e.getAttribLocation(t,a),locationSize:o}}return n}(i,m)}let C;this.getUniforms=function(){return C===void 0&&S(this),C};let w;this.getAttributes=function(){return w===void 0&&S(this),w};let T=n.rendererExtensionParallelShaderCompile===!1;return this.isReady=function(){return T===!1&&(T=i.getProgramParameter(m,bd)),T},this.destroy=function(){r.releaseStatesOfProgram(this),i.deleteProgram(m),this.program=void 0},this.type=n.shaderType,this.name=n.shaderName,this.id=xd++,this.cacheKey=t,this.usedTimes=1,this.program=m,this.vertexShader=b,this.fragmentShader=x,this}var mf=0,hf=class{constructor(){this.shaderCache=new Map,this.materialCache=new Map}update(e,t,n){let r=this._getShaderCacheForMaterial(e);return r.has(t)===!1&&(r.add(t),t.usedTimes++),r.has(n)===!1&&(r.add(n),n.usedTimes++),this}remove(e){let t=this.materialCache.get(e);for(let e of t)e.usedTimes--,e.usedTimes===0&&this.shaderCache.delete(e.code);return this.materialCache.delete(e),this}getVertexShaderStage(e){return this._getShaderStage(e.vertexShader)}getFragmentShaderStage(e){return this._getShaderStage(e.fragmentShader)}dispose(){this.shaderCache.clear(),this.materialCache.clear()}_getShaderCacheForMaterial(e){let t=this.materialCache,n=t.get(e);return n===void 0&&(n=new Set,t.set(e,n)),n}_getShaderStage(e){let t=this.shaderCache,n=t.get(e);return n===void 0&&(n=new gf(e),t.set(e,n)),n}},gf=class{constructor(e){this.id=mf++,this.code=e,this.usedTimes=0}};function _f(e,t,n,r,i,a){let o=new ba,s=new hf,c=new Set,l=[],u=new Map,d=r.logarithmicDepthBuffer,f={MeshDepthMaterial:`depth`,MeshDistanceMaterial:`distance`,MeshNormalMaterial:`normal`,MeshBasicMaterial:`basic`,MeshLambertMaterial:`lambert`,MeshPhongMaterial:`phong`,MeshToonMaterial:`toon`,MeshStandardMaterial:`physical`,MeshPhysicalMaterial:`physical`,MeshMatcapMaterial:`matcap`,LineBasicMaterial:`basic`,LineDashedMaterial:`dashed`,PointsMaterial:`points`,ShadowMaterial:`shadow`,SpriteMaterial:`sprite`};function p(e){return c.add(e),e===0?`uv`:`uv${e}`}return{getParameters:function(i,o,l,u,m,h){var g;let _=u.fog,v=m.geometry,y=i.isMeshStandardMaterial||i.isMeshLambertMaterial||i.isMeshPhongMaterial?u.environment:null,b=i.isMeshStandardMaterial||i.isMeshLambertMaterial&&!i.envMap||i.isMeshPhongMaterial&&!i.envMap,x=t.get(i.envMap||y,b),S=f[i.type],C=r.precision;i.precision!==null&&(C=r.getMaxPrecision(i.precision))!==i.precision&&li(`WebGLProgram.getParameters:`,i.precision,`not supported, using`,C,`instead.`);let w=v.morphAttributes.position||v.morphAttributes.normal||v.morphAttributes.color,T=w===void 0?0:w.length,E=0,D,O,ee,k;if(v.morphAttributes.position!==void 0&&(E=1),v.morphAttributes.normal!==void 0&&(E=2),v.morphAttributes.color!==void 0&&(E=3),S){let e=fc[S];D=e.vertexShader,O=e.fragmentShader}else{D=i.vertexShader,O=i.fragmentShader;let e=s.getVertexShaderStage(i),t=s.getFragmentShaderStage(i);s.update(i,e,t),ee=e.id,k=t.id}let A=e.getRenderTarget(),j=e.state.buffers.depth.getReversed(),M=m.isInstancedMesh===!0,N=m.isBatchedMesh===!0,te=!!i.map,ne=!!i.matcap,re=!!x,ie=re&&x.isPMREMTexture===!0,ae=!!i.aoMap,oe=!!i.lightMap,se=!!i.bumpMap&&i.wireframe===!1,P=!!i.normalMap,ce=!!i.displacementMap,F=!!i.emissiveMap,le=!!i.metalnessMap,ue=!!i.roughnessMap,I=i.anisotropy>0,de=i.clearcoat>0,fe=i.diffuseRoughness>0,pe=i.dispersion>0,me=i.retroreflectivity>0,he=i.iridescence>0,ge=i.sheen>0,_e=i.transmission>0,ve=I&&!!i.anisotropyMap,L=de&&!!i.clearcoatMap,ye=de&&!!i.clearcoatNormalMap,R=de&&!!i.clearcoatRoughnessMap,be=fe&&!!i.diffuseRoughnessMap,xe=he&&!!i.iridescenceMap,Se=he&&!!i.iridescenceThicknessMap,z=ge&&!!i.sheenColorMap,Ce=ge&&!!i.sheenRoughnessMap,we=!!i.specularMap,Te=!!i.specularColorMap,Ee=!!i.specularIntensityMap,B=_e&&!!i.transmissionMap,et=_e&&!!i.thicknessMap,V=!!i.gradientMap,H=!!i.alphaMap,tt=i.alphaTest>0,nt=!!i.alphaHash,rt=!!i.extensions,it=0;i.toneMapped&&(A===null||A.isXRRenderTarget===!0)&&(it=e.toneMapping);let at=ie?x.isCompressedCubeTexture?x.image[0].mipmaps:x.mipmaps:null,ot={shaderID:S,shaderType:i.type,shaderName:i.name,vertexShader:D,fragmentShader:O,defines:i.defines,customVertexShaderID:ee,customFragmentShaderID:k,isRawShaderMaterial:i.isRawShaderMaterial===!0,glslVersion:i.glslVersion,precision:C,batching:N,batchingColor:N&&m._colorsTexture!==null,instancing:M,instancingColor:M&&m.instanceColor!==null,instancingMorph:M&&m.morphTexture!==null,outputColorSpace:A===null?e.outputColorSpace:A.isXRRenderTarget===!0?A.texture.colorSpace:yo.workingColorSpace,alphaToCoverage:!!i.alphaToCoverage,map:te,matcap:ne,envMap:re,envMapMode:re&&x.mapping,envMapPMREM:ie,envMapMaxLod:ie?at.length-1:null,envMapSize:ie?at[0].width:null,aoMap:ae,lightMap:oe,bumpMap:se,normalMap:P,displacementMap:ce,emissiveMap:F,normalMapObjectSpace:P&&i.normalMapType===1,normalMapTangentSpace:P&&i.normalMapType===0,packedNormalMap:P&&i.normalMapType===0&&((g=i.normalMap.format)===1030||g===37490||g===36285),metalnessMap:le,roughnessMap:ue,anisotropy:I,anisotropyMap:ve,clearcoat:de,clearcoatMap:L,clearcoatNormalMap:ye,clearcoatRoughnessMap:R,diffuseRoughness:fe,diffuseRoughnessMap:be,dispersion:pe,retroreflection:me,iridescence:he,iridescenceMap:xe,iridescenceThicknessMap:Se,sheen:ge,sheenColorMap:z,sheenRoughnessMap:Ce,specularMap:we,specularColorMap:Te,specularIntensityMap:Ee,transmission:_e,transmissionMap:B,thicknessMap:et,gradientMap:V,opaque:i.transparent===!1&&i.blending===1&&i.alphaToCoverage===!1,alphaMap:H,alphaTest:tt,alphaHash:nt,combine:i.combine,mapUv:te&&p(i.map.channel),aoMapUv:ae&&p(i.aoMap.channel),lightMapUv:oe&&p(i.lightMap.channel),bumpMapUv:se&&p(i.bumpMap.channel),normalMapUv:P&&p(i.normalMap.channel),displacementMapUv:ce&&p(i.displacementMap.channel),emissiveMapUv:F&&p(i.emissiveMap.channel),metalnessMapUv:le&&p(i.metalnessMap.channel),roughnessMapUv:ue&&p(i.roughnessMap.channel),anisotropyMapUv:ve&&p(i.anisotropyMap.channel),clearcoatMapUv:L&&p(i.clearcoatMap.channel),clearcoatNormalMapUv:ye&&p(i.clearcoatNormalMap.channel),clearcoatRoughnessMapUv:R&&p(i.clearcoatRoughnessMap.channel),diffuseRoughnessMapUv:be&&p(i.diffuseRoughnessMap.channel),iridescenceMapUv:xe&&p(i.iridescenceMap.channel),iridescenceThicknessMapUv:Se&&p(i.iridescenceThicknessMap.channel),sheenColorMapUv:z&&p(i.sheenColorMap.channel),sheenRoughnessMapUv:Ce&&p(i.sheenRoughnessMap.channel),specularMapUv:we&&p(i.specularMap.channel),specularColorMapUv:Te&&p(i.specularColorMap.channel),specularIntensityMapUv:Ee&&p(i.specularIntensityMap.channel),transmissionMapUv:B&&p(i.transmissionMap.channel),thicknessMapUv:et&&p(i.thicknessMap.channel),alphaMapUv:H&&p(i.alphaMap.channel),vertexTangents:!!v.attributes.tangent&&(P||I),vertexNormals:!!v.attributes.normal,vertexColors:i.vertexColors,vertexAlphas:i.vertexColors===!0&&!!v.attributes.color&&v.attributes.color.itemSize===4,pointsUvs:m.isPoints===!0&&!!v.attributes.uv&&(te||H),fog:!!_,useFog:i.fog===!0,fogExp2:!!_&&_.isFogExp2,flatShading:i.wireframe===!1&&(i.flatShading===!0||v.attributes.normal===void 0&&P===!1&&(i.isMeshLambertMaterial||i.isMeshPhongMaterial||i.isMeshStandardMaterial||i.isMeshPhysicalMaterial)),sizeAttenuation:i.sizeAttenuation===!0,logarithmicDepthBuffer:d,reversedDepthBuffer:j,skinning:m.isSkinnedMesh===!0,hasPositionAttribute:v.attributes.position!==void 0,morphTargets:v.morphAttributes.position!==void 0,morphNormals:v.morphAttributes.normal!==void 0,morphColors:v.morphAttributes.color!==void 0,morphTargetsCount:T,morphTextureStride:E,numSunLights:o.sun.length,numDirLights:o.directional.length,numPointLights:o.point.length,numSpotLights:o.spot.length,numSpotLightMaps:o.spotLightMap.length,numRectAreaLights:o.rectArea.length,numHemiLights:o.hemi.length,numSunLightShadows:o.sunShadowMap.length,numDirLightShadows:o.directionalShadowMap.length,numPointLightShadows:o.pointShadowMap.length,numSpotLightShadows:o.spotShadowMap.length,numSpotLightShadowsWithMaps:o.numSpotLightShadowsWithMaps,numLightProbeGrids:h.filter(e=>e.texture!==null).length,numClippingPlanes:a.numPlanes,numClipIntersection:a.numIntersection,dithering:i.dithering,shadowMapEnabled:e.shadowMap.enabled&&l.length>0,shadowMapType:e.shadowMap.type,toneMapping:it,decodeVideoTexture:te&&i.map.isVideoTexture===!0&&yo.getTransfer(i.map.colorSpace)===`srgb`,decodeVideoTextureEmissive:F&&i.emissiveMap.isVideoTexture===!0&&yo.getTransfer(i.emissiveMap.colorSpace)===`srgb`,premultipliedAlpha:i.premultipliedAlpha,doubleSided:i.side===2,flipSided:i.side===1,useDepthPacking:i.depthPacking>=0,depthPacking:i.depthPacking||0,index0AttributeName:i.index0AttributeName,extensionClipCullDistance:rt&&i.extensions.clipCullDistance===!0&&n.has(`WEBGL_clip_cull_distance`),extensionMultiDraw:(rt&&i.extensions.multiDraw===!0||N)&&n.has(`WEBGL_multi_draw`),rendererExtensionParallelShaderCompile:n.has(`KHR_parallel_shader_compile`),customProgramCacheKey:i.customProgramCacheKey()};return ot.vertexUv1s=c.has(1),ot.vertexUv2s=c.has(2),ot.vertexUv3s=c.has(3),c.clear(),ot},getProgramCacheKey:function(e){let t=[];if(e.shaderID?t.push(e.shaderID):(t.push(e.customVertexShaderID),t.push(e.customFragmentShaderID)),e.defines!==void 0)for(let n in e.defines)t.push(n),t.push(e.defines[n]);return e.isRawShaderMaterial===!1&&(t.push(e.precision),t.push(e.outputColorSpace),t.push(e.envMapMode),t.push(e.envMapPMREM),t.push(e.envMapMaxLod),t.push(e.envMapSize),t.push(e.mapUv),t.push(e.alphaMapUv),t.push(e.lightMapUv),t.push(e.aoMapUv),t.push(e.bumpMapUv),t.push(e.normalMapUv),t.push(e.displacementMapUv),t.push(e.emissiveMapUv),t.push(e.metalnessMapUv),t.push(e.roughnessMapUv),t.push(e.anisotropyMapUv),t.push(e.clearcoatMapUv),t.push(e.clearcoatNormalMapUv),t.push(e.clearcoatRoughnessMapUv),t.push(e.diffuseRoughnessMapUv),t.push(e.iridescenceMapUv),t.push(e.iridescenceThicknessMapUv),t.push(e.sheenColorMapUv),t.push(e.sheenRoughnessMapUv),t.push(e.specularMapUv),t.push(e.specularColorMapUv),t.push(e.specularIntensityMapUv),t.push(e.transmissionMapUv),t.push(e.thicknessMapUv),t.push(e.combine),t.push(e.fogExp2),t.push(e.sizeAttenuation),t.push(e.morphTargetsCount),t.push(e.numSunLights),t.push(e.numDirLights),t.push(e.numPointLights),t.push(e.numSpotLights),t.push(e.numSpotLightMaps),t.push(e.numHemiLights),t.push(e.numRectAreaLights),t.push(e.numSunLightShadows),t.push(e.numDirLightShadows),t.push(e.numPointLightShadows),t.push(e.numSpotLightShadows),t.push(e.numSpotLightShadowsWithMaps),t.push(e.numLightProbeGrids),t.push(e.shadowMapType),t.push(e.toneMapping),t.push(e.numClippingPlanes),t.push(e.numClipIntersection),t.push(e.depthPacking),o.disableAll(),e.instancing&&o.enable(0),e.instancingColor&&o.enable(1),e.instancingMorph&&o.enable(2),e.matcap&&o.enable(3),e.envMap&&o.enable(4),e.normalMapObjectSpace&&o.enable(5),e.normalMapTangentSpace&&o.enable(6),e.clearcoat&&o.enable(7),e.iridescence&&o.enable(8),e.alphaTest&&o.enable(9),e.vertexColors&&o.enable(10),e.vertexAlphas&&o.enable(11),e.vertexUv1s&&o.enable(12),e.vertexUv2s&&o.enable(13),e.vertexUv3s&&o.enable(14),e.vertexTangents&&o.enable(15),e.anisotropy&&o.enable(16),e.alphaHash&&o.enable(17),e.batching&&o.enable(18),e.dispersion&&o.enable(19),e.retroreflection&&o.enable(24),e.diffuseRoughness&&o.enable(25),e.batchingColor&&o.enable(20),e.gradientMap&&o.enable(21),e.packedNormalMap&&o.enable(22),e.vertexNormals&&o.enable(23),t.push(o.mask),o.disableAll(),e.fog&&o.enable(0),e.useFog&&o.enable(1),e.flatShading&&o.enable(2),e.logarithmicDepthBuffer&&o.enable(3),e.reversedDepthBuffer&&o.enable(4),e.skinning&&o.enable(5),e.morphTargets&&o.enable(6),e.morphNormals&&o.enable(7),e.morphColors&&o.enable(8),e.premultipliedAlpha&&o.enable(9),e.shadowMapEnabled&&o.enable(10),e.doubleSided&&o.enable(11),e.flipSided&&o.enable(12),e.useDepthPacking&&o.enable(13),e.dithering&&o.enable(14),e.transmission&&o.enable(15),e.sheen&&o.enable(16),e.opaque&&o.enable(17),e.pointsUvs&&o.enable(18),e.decodeVideoTexture&&o.enable(19),e.decodeVideoTextureEmissive&&o.enable(20),e.alphaToCoverage&&o.enable(21),e.numLightProbeGrids>0&&o.enable(22),e.hasPositionAttribute&&o.enable(23),t.push(o.mask)),t.push(e.customProgramCacheKey),t.join()},getUniforms:function(e){let t=f[e.type],n;if(t){let e=fc[t];n=yt.clone(e.uniforms)}else n=e.uniforms;return n},acquireProgram:function(t,n){let r=u.get(n);return r===void 0?(r=new pf(e,n,t,i),l.push(r),u.set(n,r)):++r.usedTimes,r},releaseProgram:function(e){if(--e.usedTimes===0){let t=l.indexOf(e);l[t]=l[l.length-1],l.pop(),u.delete(e.cacheKey),e.destroy()}},releaseShaderCache:function(e){s.remove(e)},programs:l,dispose:function(){s.dispose()}}}function vf(){let e=new WeakMap;return{has:function(t){return e.has(t)},get:function(t){let n=e.get(t);return n===void 0&&(n={},e.set(t,n)),n},remove:function(t){e.delete(t)},update:function(t,n,r){e.get(t)[n]=r},dispose:function(){e=new WeakMap}}}function yf(e,t){return e.groupOrder===t.groupOrder?e.renderOrder===t.renderOrder?e.material.id===t.material.id?e.materialVariant===t.materialVariant?e.z===t.z?e.id-t.id:e.z-t.z:e.materialVariant-t.materialVariant:e.material.id-t.material.id:e.renderOrder-t.renderOrder:e.groupOrder-t.groupOrder}function bf(e,t){return e.groupOrder===t.groupOrder?e.renderOrder===t.renderOrder?e.z===t.z?e.id-t.id:t.z-e.z:e.renderOrder-t.renderOrder:e.groupOrder-t.groupOrder}function xf(){let e=[],t=0,n=[],r=[],i=[];function a(e){let t=0;return e.isInstancedMesh&&(t+=2),e.isSkinnedMesh&&(t+=1),t}function o(n,r,i,o,s,c){let l=e[t];return l===void 0?(l={id:n.id,object:n,geometry:r,material:i,materialVariant:a(n),groupOrder:o,renderOrder:n.renderOrder,z:s,group:c},e[t]=l):(l.id=n.id,l.object=n,l.geometry=r,l.material=i,l.materialVariant=a(n),l.groupOrder=o,l.renderOrder=n.renderOrder,l.z=s,l.group=c),t++,l}return{opaque:n,transmissive:r,transparent:i,init:function(){t=0,n.length=0,r.length=0,i.length=0},push:function(e,t,a,s,c,l,u){u.reversedDepth===!0&&(c=-c);let d=o(e,t,a,s,c,l);a.transmission>0?r.push(d):a.transparent===!0?i.push(d):n.push(d)},unshift:function(e,t,a,s,c,l){let u=o(e,t,a,s,c,l);a.transmission>0?r.unshift(u):a.transparent===!0?i.unshift(u):n.unshift(u)},finish:function(){for(let n=t,r=e.length;n<r;n++){let t=e[n];if(t.id===null)break;t.id=null,t.object=null,t.geometry=null,t.material=null,t.group=null}},sort:function(e,t){n.length>1&&n.sort(e||yf),r.length>1&&r.sort(t||bf),i.length>1&&i.sort(t||bf)}}}function Sf(){let e=new WeakMap;return{get:function(t,n){let r=e.get(t),i;return r===void 0?(i=new xf,e.set(t,[i])):n>=r.length?(i=new xf,r.push(i)):i=r[n],i},dispose:function(){e=new WeakMap}}}function Cf(){let e={};return{get:function(t){if(e[t.id]!==void 0)return e[t.id];let n;switch(t.type){case`SunLight`:case`DirectionalLight`:n={direction:new Ca,color:new R};break;case`SpotLight`:n={position:new Ca,direction:new Ca,color:new R,distance:0,coneCos:0,penumbraCos:0,decay:0};break;case`PointLight`:n={position:new Ca,color:new R,distance:0,decay:0};break;case`HemisphereLight`:n={direction:new Ca,skyColor:new R,groundColor:new R};break;case`RectAreaLight`:n={color:new R,position:new Ca,halfWidth:new Ca,halfHeight:new Ca}}return e[t.id]=n,n}}}var wf=0;function Tf(e,t){return(t.castShadow?2:0)-(e.castShadow?2:0)+ +!!t.map-!!e.map}function Ef(e){let t=new Cf,n=function(){let e={};return{get:function(t){if(e[t.id]!==void 0)return e[t.id];let n;switch(t.type){case`SunLight`:case`DirectionalLight`:case`SpotLight`:n={shadowIntensity:1,shadowBias:0,shadowNormalBias:0,shadowRadius:1,shadowMapSize:new gt};break;case`PointLight`:n={shadowIntensity:1,shadowBias:0,shadowNormalBias:0,shadowRadius:1,shadowMapSize:new gt,shadowCameraNear:1,shadowCameraFar:1e3}}return e[t.id]=n,n}}}(),r={version:0,hash:{sunLength:-1,directionalLength:-1,pointLength:-1,spotLength:-1,rectAreaLength:-1,hemiLength:-1,numSunShadows:-1,numDirectionalShadows:-1,numPointShadows:-1,numSpotShadows:-1,numSpotMaps:-1},ambient:[0,0,0],sun:[],sunShadow:[],sunShadowMap:[],sunShadowMatrix:[],sunShadowCascade:[],directional:[],directionalShadow:[],directionalShadowMap:[],directionalShadowMatrix:[],spot:[],spotLightMap:[],spotShadow:[],spotShadowMap:[],spotLightMatrix:[],rectArea:[],rectAreaLTC1:null,rectAreaLTC2:null,point:[],pointShadow:[],pointShadowMap:[],pointShadowMatrix:[],hemi:[],numSpotLightShadowsWithMaps:0},i=new Ca,a=new xn,o=new xn;return{setup:function(i){let a=0,o=0,s=0,c=0,l=0,u=0,d=0,f=0,p=0,m=0,h=0,g=0,_=0,v=0,y=0,b=0;i.sort(Tf);for(let e=0,x=i.length;e<x;e++){let x=i[e],S=x.color,C=x.intensity,w=x.distance,T=null;if(x.shadow&&x.shadow.map&&(T=x.shadow.map.texture.format===1030?x.shadow.map.texture:x.shadow.map.depthTexture||x.shadow.map.texture),x.isAmbientLight)a+=S.r*C,o+=S.g*C,s+=S.b*C;else if(x.isSunLight){let e=t.get(x);if(e.color.copy(x.color).multiplyScalar(x.intensity),x.castShadow){let e=x.shadow,t=n.get(x);t.shadowIntensity=e.intensity,t.shadowBias=e.bias,t.shadowNormalBias=e.normalBias,t.shadowRadius=e.radius,t.shadowMapSize.copy(e.mapSize).multiply(e.getFrameExtents()),r.sunShadow[l]=t,r.sunShadowMap[l]=T;let i=e.getViewportCount();for(let t=0;t<i;t++)r.sunShadowMatrix[u+t]=e.getMatrix(t),r.sunShadowCascade[u+t]=e._cascadeData[t];u+=i,l++}r.sun[c]=e,c++}else if(x.isDirectionalLight){let e=t.get(x);if(e.color.copy(x.color).multiplyScalar(x.intensity),x.castShadow){let e=x.shadow,t=n.get(x);t.shadowIntensity=e.intensity,t.shadowBias=e.bias,t.shadowNormalBias=e.normalBias,t.shadowRadius=e.radius,t.shadowMapSize=e.mapSize,r.directionalShadow[d]=t,r.directionalShadowMap[d]=T,r.directionalShadowMatrix[d]=x.shadow.matrix,g++}r.directional[d]=e,d++}else if(x.isSpotLight){let e=t.get(x);e.position.setFromMatrixPosition(x.matrixWorld),e.color.copy(S).multiplyScalar(C),e.distance=w,e.coneCos=Math.cos(x.angle),e.penumbraCos=Math.cos(x.angle*(1-x.penumbra)),e.decay=x.decay,r.spot[p]=e;let i=x.shadow;if(x.map&&(r.spotLightMap[y]=x.map,y++,i.updateMatrices(x),x.castShadow&&b++),r.spotLightMatrix[p]=i.matrix,x.castShadow){let e=n.get(x);e.shadowIntensity=i.intensity,e.shadowBias=i.bias,e.shadowNormalBias=i.normalBias,e.shadowRadius=i.radius,e.shadowMapSize=i.mapSize,r.spotShadow[p]=e,r.spotShadowMap[p]=T,v++}p++}else if(x.isRectAreaLight){let e=t.get(x);e.color.copy(S).multiplyScalar(C),e.halfWidth.set(x.width*.5,0,0),e.halfHeight.set(0,x.height*.5,0),r.rectArea[m]=e,m++}else if(x.isPointLight){let e=t.get(x);if(e.color.copy(x.color).multiplyScalar(x.intensity),e.distance=x.distance,e.decay=x.decay,x.castShadow){let e=x.shadow,t=n.get(x);t.shadowIntensity=e.intensity,t.shadowBias=e.bias,t.shadowNormalBias=e.normalBias,t.shadowRadius=e.radius,t.shadowMapSize=e.mapSize,t.shadowCameraNear=e.camera.near,t.shadowCameraFar=e.camera.far,r.pointShadow[f]=t,r.pointShadowMap[f]=T,r.pointShadowMatrix[f]=x.shadow.matrix,_++}r.point[f]=e,f++}else if(x.isHemisphereLight){let e=t.get(x);e.skyColor.copy(x.color).multiplyScalar(C),e.groundColor.copy(x.groundColor).multiplyScalar(C),r.hemi[h]=e,h++}}m>0&&(e.has(`OES_texture_float_linear`)===!0?(r.rectAreaLTC1=X.LTC_FLOAT_1,r.rectAreaLTC2=X.LTC_FLOAT_2):(r.rectAreaLTC1=X.LTC_HALF_1,r.rectAreaLTC2=X.LTC_HALF_2)),r.ambient[0]=a,r.ambient[1]=o,r.ambient[2]=s;let x=r.hash;(x.sunLength!==c||x.directionalLength!==d||x.pointLength!==f||x.spotLength!==p||x.rectAreaLength!==m||x.hemiLength!==h||x.numSunShadows!==l||x.numDirectionalShadows!==g||x.numPointShadows!==_||x.numSpotShadows!==v||x.numSpotMaps!==y)&&(r.sun.length=c,r.directional.length=d,r.spot.length=p,r.rectArea.length=m,r.point.length=f,r.hemi.length=h,r.sunShadow.length=l,r.sunShadowMap.length=l,r.sunShadowMatrix.length=u,r.sunShadowCascade.length=u,r.directionalShadow.length=g,r.directionalShadowMap.length=g,r.directionalShadowMatrix.length=g,r.pointShadow.length=_,r.pointShadowMap.length=_,r.pointShadowMatrix.length=_,r.spotShadow.length=v,r.spotShadowMap.length=v,r.spotLightMatrix.length=v+y-b,r.spotLightMap.length=y,r.numSpotLightShadowsWithMaps=b,x.sunLength=c,x.directionalLength=d,x.pointLength=f,x.spotLength=p,x.rectAreaLength=m,x.hemiLength=h,x.numSunShadows=l,x.numDirectionalShadows=g,x.numPointShadows=_,x.numSpotShadows=v,x.numSpotMaps=y,r.version=wf++)},setupView:function(e,t){let n=0,s=0,c=0,l=0,u=0,d=0,f=t.matrixWorldInverse;for(let t=0,p=e.length;t<p;t++){let p=e[t];if(p.isSunLight){let e=r.sun[n];e.direction.setFromMatrixPosition(p.matrixWorld),e.direction.transformDirection(f),n++}else if(p.isDirectionalLight){let e=r.directional[s];e.direction.setFromMatrixPosition(p.matrixWorld),i.setFromMatrixPosition(p.target.matrixWorld),e.direction.sub(i),e.direction.transformDirection(f),s++}else if(p.isSpotLight){let e=r.spot[l];e.position.setFromMatrixPosition(p.matrixWorld),e.position.applyMatrix4(f),e.direction.setFromMatrixPosition(p.matrixWorld),i.setFromMatrixPosition(p.target.matrixWorld),e.direction.sub(i),e.direction.transformDirection(f),l++}else if(p.isRectAreaLight){let e=r.rectArea[u];e.position.setFromMatrixPosition(p.matrixWorld),e.position.applyMatrix4(f),o.identity(),a.copy(p.matrixWorld),a.premultiply(f),o.extractRotation(a),e.halfWidth.set(p.width*.5,0,0),e.halfHeight.set(0,p.height*.5,0),e.halfWidth.applyMatrix4(o),e.halfHeight.applyMatrix4(o),u++}else if(p.isPointLight){let e=r.point[c];e.position.setFromMatrixPosition(p.matrixWorld),e.position.applyMatrix4(f),c++}else if(p.isHemisphereLight){let e=r.hemi[d];e.direction.setFromMatrixPosition(p.matrixWorld),e.direction.transformDirection(f),d++}}},state:r}}function ep(e){let t=new Ef(e),n=[],r=[],i=[],a={lightsArray:n,shadowsArray:r,lightProbeGridArray:i,camera:null,lights:t,transmissionRenderTarget:{},textureUnits:0};return{init:function(e){a.camera=e,n.length=0,r.length=0,i.length=0},state:a,setupLights:function(){t.setup(n),i.sort((e,t)=>e.priority-t.priority||e.id-t.id)},setupLightsView:function(e){t.setupView(n,e)},pushLight:function(e){e.isLightProbeGrid?i.push(e):n.push(e)},pushShadow:function(e){r.push(e)}}}function tp(e){let t=new WeakMap;return{get:function(n,r=0){let i=t.get(n),a;return i===void 0?(a=new ep(e),t.set(n,[a])):r>=i.length?(a=new ep(e),i.push(a)):a=i[r],a},dispose:function(){t=new WeakMap}}}var np=`void main() {
	gl_Position = vec4( position, 1.0 );
}`,rp=`uniform sampler2D shadow_pass;
uniform vec2 resolution;
uniform float radius;
void main() {
	const float samples = float( VSM_SAMPLES );
	float mean = 0.0;
	float squared_mean = 0.0;
	float uvStride = samples <= 1.0 ? 0.0 : 2.0 / ( samples - 1.0 );
	float uvStart = samples <= 1.0 ? 0.0 : - 1.0;
	for ( float i = 0.0; i < samples; i ++ ) {
		float uvOffset = uvStart + i * uvStride;
		#ifdef HORIZONTAL_PASS
			vec2 distribution = textureLod( shadow_pass, ( gl_FragCoord.xy + vec2( uvOffset, 0.0 ) * radius ) / resolution, 0.0 ).rg;
			mean += distribution.x;
			squared_mean += distribution.y * distribution.y + distribution.x * distribution.x;
		#else
			float depth = textureLod( shadow_pass, ( gl_FragCoord.xy + vec2( 0.0, uvOffset ) * radius ) / resolution, 0.0 ).r;
			mean += depth;
			squared_mean += depth * depth;
		#endif
	}
	mean = mean / samples;
	squared_mean = squared_mean / samples;
	float std_dev = sqrt( max( 0.0, squared_mean - mean * mean ) );
	gl_FragColor = vec4( mean, std_dev, 0.0, 1.0 );
}`,ip=[new Ca(1,0,0),new Ca(-1,0,0),new Ca(0,1,0),new Ca(0,-1,0),new Ca(0,0,1),new Ca(0,0,-1)],ap=[new Ca(0,-1,0),new Ca(0,-1,0),new Ca(0,0,1),new Ca(0,0,-1),new Ca(0,-1,0),new Ca(0,-1,0)],op=new xn,sp=new Ca,cp=new Ca;function lp(e,t,n){let r=new eo,i=new gt,a=new gt,o=new pt,s=new xe,c=new wn,l={},u=n.maxTextureSize,d={0:1,1:0,2:2},f=new ge({defines:{VSM_SAMPLES:8},uniforms:{shadow_pass:{value:null},resolution:{value:new gt},radius:{value:4}},vertexShader:np,fragmentShader:rp}),p=f.clone();p.defines.HORIZONTAL_PASS=1;let m=new bt;m.setAttribute(`position`,new dt(new Float32Array([-1,-1,.5,3,-1,.5,-1,3,.5]),3));let h=new hn(m,f),g=this;this.enabled=!1,this.autoUpdate=!0,this.needsUpdate=!1,this.type=1;let _=this.type;this.render=function(t,n,s){if(g.enabled===!1||g.autoUpdate===!1&&g.needsUpdate===!1||t.length===0)return;this.type===2&&(li(`WebGLShadowMap: PCFSoftShadowMap has been removed. Using PCFShadowMap instead.`),this.type=1);let c=e.getRenderTarget(),l=e.getActiveCubeFace(),d=e.getActiveMipmapLevel(),f=e.state;f.setBlending(0),f.buffers.depth.getReversed()===!0?f.buffers.color.setClear(0,0,0,0):f.buffers.color.setClear(1,1,1,1),f.buffers.depth.setTest(!0),f.setScissorTest(!1);let p=_!==this.type;p&&n.traverse(function(e){e.material&&(Array.isArray(e.material)?e.material.forEach(e=>e.needsUpdate=!0):e.material.needsUpdate=!0)});for(let c=0,l=t.length;c<l;c++){let l=t[c],d=l.shadow;if(d===void 0){li(`WebGLShadowMap:`,l,`has no shadow.`);continue}if(d.autoUpdate===!1&&d.needsUpdate===!1)continue;i.copy(d.mapSize);let m=d.getFrameExtents();i.multiply(m),a.copy(d.mapSize),(i.x>u||i.y>u)&&(i.x>u&&(a.x=Math.floor(u/m.x),i.x=a.x*m.x,d.mapSize.x=a.x),i.y>u&&(a.y=Math.floor(u/m.y),i.y=a.y*m.y,d.mapSize.y=a.y));let h=e.state.buffers.depth.getReversed();if(d.camera._reversedDepth=h,d.map===null||p===!0){if(d.map!==null&&(d.map.depthTexture!==null&&(d.map.depthTexture.dispose(),d.map.depthTexture=null),d.map.dispose()),this.type===3){if(l.isPointLight){li(`WebGLShadowMap: VSM shadow maps are not supported for PointLights. Use PCF or BasicShadowMap instead.`);continue}d.map=new cr(i.x,i.y,{format:gr,type:ro,minFilter:ca,magFilter:ca,generateMipmaps:!1}),d.map.texture.name=l.name+`.shadowMap`,d.map.depthTexture=new lr(i.x,i.y,fa),d.map.depthTexture.name=l.name+`.shadowMapDepth`,d.map.depthTexture.format=or,d.map.depthTexture.compareFunction=null,d.map.depthTexture.minFilter=B,d.map.depthTexture.magFilter=B}else l.isPointLight?(d.map=new nc(i.x),d.map.depthTexture=new Sn(i.x,st)):(d.map=new cr(i.x,i.y),d.map.depthTexture=new lr(i.x,i.y,st)),d.map.depthTexture.name=l.name+`.shadowMap`,d.map.depthTexture.format=or,this.type===1?(d.map.depthTexture.compareFunction=h?518:515,d.map.depthTexture.minFilter=ca,d.map.depthTexture.magFilter=ca):(d.map.depthTexture.compareFunction=null,d.map.depthTexture.minFilter=B,d.map.depthTexture.magFilter=B);d.camera.updateProjectionMatrix()}d.map.isWebGLCubeRenderTarget!==!0&&(d.map.width!==i.x||d.map.height!==i.y)&&d.map.setSize(i.x,i.y);let g=d.map.isWebGLCubeRenderTarget?6:d.getViewportCount();l.isPointLight!==!0&&d.updateMatrices(l,s);let _=d.camera.layers.mask&0xfffffffe?d.camera.layers:s.layers;for(let t=0;t<g;t++){let i=d.getCamera(t);if(l.isPointLight){let e=d.camera,n=d.matrix,r=l.distance||e.far;r!==e.far&&(e.far=r,e.updateProjectionMatrix()),sp.setFromMatrixPosition(l.matrixWorld),e.position.copy(sp),cp.copy(e.position),cp.add(ip[t]),e.up.copy(ap[t]),e.lookAt(cp),e.updateMatrixWorld(),n.makeTranslation(-sp.x,-sp.y,-sp.z),op.multiplyMatrices(e.projectionMatrix,e.matrixWorldInverse),d._frustum.setFromProjectionMatrix(op,e.coordinateSystem,e.reversedDepth)}if(d.map.isWebGLCubeRenderTarget)e.setRenderTarget(d.map,t),e.clear();else{t===0&&(e.setRenderTarget(d.map),e.clear());let n=d.getViewport(t);o.set(a.x*n.x,a.y*n.y,a.x*n.z,a.y*n.w),f.viewport(o)}r=d.getFrustum(t),b(n,s,i,l,_,this.type)}d.isPointLightShadow!==!0&&this.type===3&&v(d,s),d.needsUpdate=!1}_=this.type,g.needsUpdate=!1,e.setRenderTarget(c,l,d)};function v(n,r){let a=t.update(h);f.defines.VSM_SAMPLES!==n.blurSamples&&(f.defines.VSM_SAMPLES=n.blurSamples,p.defines.VSM_SAMPLES=n.blurSamples,f.needsUpdate=!0,p.needsUpdate=!0),n.mapPass===null?n.mapPass=new cr(i.x,i.y,{format:gr,type:ro}):(n.mapPass.width!==n.map.width||n.mapPass.height!==n.map.height)&&n.mapPass.setSize(n.map.width,n.map.height),f.uniforms.shadow_pass.value=n.map.depthTexture,f.uniforms.resolution.value.set(n.map.width,n.map.height),f.uniforms.radius.value=n.radius,e.setRenderTarget(n.mapPass),e.clear(),e.renderBufferDirect(r,null,a,f,h,null),p.uniforms.shadow_pass.value=n.mapPass.texture,p.uniforms.resolution.value.set(n.map.width,n.map.height),p.uniforms.radius.value=n.radius,e.setRenderTarget(n.map),e.clear(),e.renderBufferDirect(r,null,a,p,h,null)}function y(t,n,r,i){let a=null,o=r.isPointLight===!0?t.customDistanceMaterial:t.customDepthMaterial;if(o!==void 0)a=o;else if(a=r.isPointLight===!0?c:s,e.localClippingEnabled&&n.clipShadows===!0&&Array.isArray(n.clippingPlanes)&&n.clippingPlanes.length!==0||n.displacementMap&&n.displacementScale!==0||n.alphaMap&&n.alphaTest>0||n.map&&n.alphaTest>0||n.alphaToCoverage===!0){let e=a.uuid,t=n.uuid,r=l[e];r===void 0&&(r={},l[e]=r);let i=r[t];i===void 0&&(i=a.clone(),r[t]=i,n.addEventListener(`dispose`,x)),a=i}if(a.visible=n.visible,a.wireframe=n.wireframe,i===3?a.side=n.shadowSide===null?n.side:n.shadowSide:a.side=n.shadowSide===null?d[n.side]:n.shadowSide,a.alphaMap=n.alphaMap,a.alphaTest=n.alphaToCoverage===!0?.5:n.alphaTest,a.map=n.map,a.clipShadows=n.clipShadows,a.clippingPlanes=n.clippingPlanes,a.clipIntersection=n.clipIntersection,a.displacementMap=n.displacementMap,a.displacementScale=n.displacementScale,a.displacementBias=n.displacementBias,a.wireframeLinewidth=n.wireframeLinewidth,a.linewidth=n.linewidth,r.isPointLight===!0&&a.isMeshDistanceMaterial===!0){let t=e.properties.get(a);t.light=r}return a}function b(n,i,a,o,s,c){if(n.visible===!1)return;if(n.layers.test(s)&&(n.isMesh||n.isLine||n.isPoints)&&(n.castShadow||n.receiveShadow&&c===3)&&(!n.frustumCulled||n.intersectsFrustum(r))){n.modelViewMatrix.multiplyMatrices(a.matrixWorldInverse,n.matrixWorld);let r=t.update(n),s=n.material;if(Array.isArray(s)){let t=r.groups;for(let l=0,u=t.length;l<u;l++){let u=t[l],d=s[u.materialIndex];if(d&&d.visible){let t=y(n,d,o,c);n.onBeforeShadow(e,n,i,a,r,t,u),e.renderBufferDirect(a,null,r,t,n,u),n.onAfterShadow(e,n,i,a,r,t,u)}}}else if(s.visible){let t=y(n,s,o,c);n.onBeforeShadow(e,n,i,a,r,t,null),e.renderBufferDirect(a,null,r,t,n,null),n.onAfterShadow(e,n,i,a,r,t,null)}}let l=n.children;for(let e=0,t=l.length;e<t;e++)b(l[e],i,a,o,s,c)}function x(e){e.target.removeEventListener(`dispose`,x);for(let t in l){let n=l[t],r=e.target.uuid;r in n&&(n[r].dispose(),delete n[r])}}}function up(e,t){let n=new function(){let t=!1,n=new pt,r=null,i=new pt(0,0,0,0);return{setMask:function(n){r!==n&&!t&&(e.colorMask(n,n,n,n),r=n)},setLocked:function(e){t=e},setClear:function(t,r,a,o,s){s===!0&&(t*=o,r*=o,a*=o),n.set(t,r,a,o),i.equals(n)===!1&&(e.clearColor(t,r,a,o),i.copy(n))},reset:function(){t=!1,r=null,i.set(-1,0,0,0)}}},r=new function(){let n=!1,r=!1,i=null,a=null,o=null;return{setReversed:function(e){if(r!==e){let n=t.get(`EXT_clip_control`);e?n.clipControlEXT(n.LOWER_LEFT_EXT,n.ZERO_TO_ONE_EXT):n.clipControlEXT(n.LOWER_LEFT_EXT,n.NEGATIVE_ONE_TO_ONE_EXT),r=e;let i=o;o=null,this.setClear(i)}},getReversed:function(){return r},setTest:function(t){t?se(e.DEPTH_TEST):P(e.DEPTH_TEST)},setMask:function(t){i!==t&&!n&&(e.depthMask(t),i=t)},setFunc:function(t){if(r&&(t=Sr[t]),a!==t){switch(t){case 0:e.depthFunc(e.NEVER);break;case 1:e.depthFunc(e.ALWAYS);break;case 2:e.depthFunc(e.LESS);break;case 3:e.depthFunc(e.LEQUAL);break;case 4:e.depthFunc(e.EQUAL);break;case 5:e.depthFunc(e.GEQUAL);break;case 6:e.depthFunc(e.GREATER);break;case 7:e.depthFunc(e.NOTEQUAL);break;default:e.depthFunc(e.LEQUAL)}a=t}},setLocked:function(e){n=e},setClear:function(t){o!==t&&(o=t,r&&(t=1-t),e.clearDepth(t))},reset:function(){n=!1,i=null,a=null,o=null,r=!1}}},i=new function(){let t=!1,n=null,r=null,i=null,a=null,o=null,s=null,c=null,l=null;return{setTest:function(n){t||(n?se(e.STENCIL_TEST):P(e.STENCIL_TEST))},setMask:function(r){n!==r&&!t&&(e.stencilMask(r),n=r)},setFunc:function(t,n,o){(r!==t||i!==n||a!==o)&&(e.stencilFunc(t,n,o),r=t,i=n,a=o)},setOp:function(t,n,r){(o!==t||s!==n||c!==r)&&(e.stencilOp(t,n,r),o=t,s=n,c=r)},setLocked:function(e){t=e},setClear:function(t){l!==t&&(e.clearStencil(t),l=t)},reset:function(){t=!1,n=null,r=null,i=null,a=null,o=null,s=null,c=null,l=null}}},a={},o=new WeakMap,s={},c={},l={},u=new WeakMap,d=[],f=null,p=!1,m=null,h=null,g=null,_=null,v=null,y=null,b=null,x=new R(0,0,0),S=0,C=!1,w=null,T=null,E=null,D=null,O=null,ee=e.getParameter(e.MAX_COMBINED_TEXTURE_IMAGE_UNITS),k=!1,A=0,j=e.getParameter(e.VERSION);j.indexOf(`WebGL`)===-1?j.indexOf(`OpenGL ES`)!==-1&&(A=parseFloat(/^OpenGL ES (\d)/.exec(j)[1]),k=A>=2):(A=parseFloat(/^WebGL (\d)/.exec(j)[1]),k=A>=1);let M=null,N={},te=e.getParameter(e.SCISSOR_BOX),ne=e.getParameter(e.VIEWPORT),re=new pt().fromArray(te),ie=new pt().fromArray(ne);function ae(t,n,r,i){let a=new Uint8Array(4),o=e.createTexture();e.bindTexture(t,o),e.texParameteri(t,e.TEXTURE_MIN_FILTER,e.NEAREST),e.texParameteri(t,e.TEXTURE_MAG_FILTER,e.NEAREST);for(let o=0;o<r;o++)t===e.TEXTURE_3D||t===e.TEXTURE_2D_ARRAY?e.texImage3D(n,0,e.RGBA,1,1,i,0,e.RGBA,e.UNSIGNED_BYTE,a):e.texImage2D(n+o,0,e.RGBA,1,1,0,e.RGBA,e.UNSIGNED_BYTE,a);return o}let oe={};oe[e.TEXTURE_2D]=ae(e.TEXTURE_2D,e.TEXTURE_2D,1),oe[e.TEXTURE_CUBE_MAP]=ae(e.TEXTURE_CUBE_MAP,e.TEXTURE_CUBE_MAP_POSITIVE_X,6),oe[e.TEXTURE_2D_ARRAY]=ae(e.TEXTURE_2D_ARRAY,e.TEXTURE_2D_ARRAY,1,1),oe[e.TEXTURE_3D]=ae(e.TEXTURE_3D,e.TEXTURE_3D,1,1),n.setClear(0,0,0,1),r.setClear(1),i.setClear(0),se(e.DEPTH_TEST),r.setFunc(3),ue(!1),I(1),se(e.CULL_FACE),le(0);function se(t){s[t]!==!0&&(e.enable(t),s[t]=!0)}function P(t){s[t]!==!1&&(e.disable(t),s[t]=!1)}let ce={100:e.FUNC_ADD,101:e.FUNC_SUBTRACT,102:e.FUNC_REVERSE_SUBTRACT};ce[103]=e.MIN,ce[104]=e.MAX;let F={200:e.ZERO,201:e.ONE,202:e.SRC_COLOR,204:e.SRC_ALPHA,210:e.SRC_ALPHA_SATURATE,208:e.DST_COLOR,206:e.DST_ALPHA,203:e.ONE_MINUS_SRC_COLOR,205:e.ONE_MINUS_SRC_ALPHA,209:e.ONE_MINUS_DST_COLOR,207:e.ONE_MINUS_DST_ALPHA,211:e.CONSTANT_COLOR,212:e.ONE_MINUS_CONSTANT_COLOR,213:e.CONSTANT_ALPHA,214:e.ONE_MINUS_CONSTANT_ALPHA};function le(t,n,r,i,a,o,s,c,l,u){if(t===0)p===!0&&(P(e.BLEND),p=!1);else if(p===!1&&(se(e.BLEND),p=!0),t!==5){if(t!==m||u!==C){if((h!==100||v!==100)&&(e.blendEquation(e.FUNC_ADD),h=100,v=100),u)switch(t){case 1:e.blendFuncSeparate(e.ONE,e.ONE_MINUS_SRC_ALPHA,e.ONE,e.ONE_MINUS_SRC_ALPHA);break;case 2:e.blendFunc(e.ONE,e.ONE);break;case 3:e.blendFuncSeparate(e.ZERO,e.ONE_MINUS_SRC_COLOR,e.ZERO,e.ONE);break;case 4:e.blendFuncSeparate(e.DST_COLOR,e.ONE_MINUS_SRC_ALPHA,e.ZERO,e.ONE);break;default:ni(`WebGLState: Invalid blending: `,t)}else switch(t){case 1:e.blendFuncSeparate(e.SRC_ALPHA,e.ONE_MINUS_SRC_ALPHA,e.ONE,e.ONE_MINUS_SRC_ALPHA);break;case 2:e.blendFuncSeparate(e.SRC_ALPHA,e.ONE,e.ONE,e.ONE);break;case 3:ni(`WebGLState: SubtractiveBlending requires material.premultipliedAlpha = true`);break;case 4:ni(`WebGLState: MultiplyBlending requires material.premultipliedAlpha = true`);break;default:ni(`WebGLState: Invalid blending: `,t)}g=null,_=null,y=null,b=null,x.set(0,0,0),S=0,m=t,C=u}}else a||=n,o||=r,s||=i,(n!==h||a!==v)&&(e.blendEquationSeparate(ce[n],ce[a]),h=n,v=a),(r!==g||i!==_||o!==y||s!==b)&&(e.blendFuncSeparate(F[r],F[i],F[o],F[s]),g=r,_=i,y=o,b=s),(c.equals(x)===!1||l!==S)&&(e.blendColor(c.r,c.g,c.b,l),x.copy(c),S=l),m=t,C=!1}function ue(t){w!==t&&(t?e.frontFace(e.CW):e.frontFace(e.CCW),w=t)}function I(t){t===0?P(e.CULL_FACE):(se(e.CULL_FACE),t!==T&&(t===1?e.cullFace(e.BACK):t===2?e.cullFace(e.FRONT):e.cullFace(e.FRONT_AND_BACK))),T=t}function de(t,n,i){t?(se(e.POLYGON_OFFSET_FILL),(D!==n||O!==i)&&(D=n,O=i,r.getReversed()&&(n=-n,i=-i),e.polygonOffset(n,i))):P(e.POLYGON_OFFSET_FILL)}return{buffers:{color:n,depth:r,stencil:i},enable:se,disable:P,bindFramebuffer:function(t,n){return t===e.FRAMEBUFFER?l[e.DRAW_FRAMEBUFFER]===n&&l[e.READ_FRAMEBUFFER]===n?!1:(e.bindFramebuffer(e.FRAMEBUFFER,n),l[e.DRAW_FRAMEBUFFER]=n,l[e.READ_FRAMEBUFFER]=n,!0):l[t]!==n&&(e.bindFramebuffer(t,n),l[t]=n,!0)},getBoundFramebuffer:function(t){return t===e.FRAMEBUFFER&&(t=e.DRAW_FRAMEBUFFER),l[t]||null},drawBuffers:function(t,n){let r=d,i=!1;if(t){(r=u.get(n))===void 0&&(r=[],u.set(n,r));let a=t.textures;if(r.length!==a.length||r[0]!==e.COLOR_ATTACHMENT0){for(let t=0,n=a.length;t<n;t++)r[t]=e.COLOR_ATTACHMENT0+t;r.length=a.length,i=!0}}else r[0]!==e.BACK&&(r[0]=e.BACK,i=!0);i&&e.drawBuffers(r)},useProgram:function(t){return f!==t&&(e.useProgram(t),f=t,!0)},setBlending:le,setMaterial:function(t,a){t.side===2?P(e.CULL_FACE):se(e.CULL_FACE);let o=t.side===1;a&&(o=!o),ue(o),t.blending===1&&t.transparent===!1?le(0):le(t.blending,t.blendEquation,t.blendSrc,t.blendDst,t.blendEquationAlpha,t.blendSrcAlpha,t.blendDstAlpha,t.blendColor,t.blendAlpha,t.premultipliedAlpha),r.setFunc(t.depthFunc),r.setTest(t.depthTest),r.setMask(t.depthWrite),n.setMask(t.colorWrite);let s=t.stencilWrite;i.setTest(s),s&&(i.setMask(t.stencilWriteMask),i.setFunc(t.stencilFunc,t.stencilRef,t.stencilFuncMask),i.setOp(t.stencilFail,t.stencilZFail,t.stencilZPass)),de(t.polygonOffset,t.polygonOffsetFactor,t.polygonOffsetUnits),t.alphaToCoverage===!0?se(e.SAMPLE_ALPHA_TO_COVERAGE):P(e.SAMPLE_ALPHA_TO_COVERAGE)},setFlipSided:ue,setCullFace:I,setLineWidth:function(t){t!==E&&(k&&e.lineWidth(t),E=t)},setPolygonOffset:de,setScissorTest:function(t){t?se(e.SCISSOR_TEST):P(e.SCISSOR_TEST)},activeTexture:function(t){t===void 0&&(t=e.TEXTURE0+ee-1),M!==t&&(e.activeTexture(t),M=t)},bindTexture:function(t,n,r){r===void 0&&(r=M===null?e.TEXTURE0+ee-1:M);let i=N[r];i===void 0&&(i={type:void 0,texture:void 0},N[r]=i),(i.type!==t||i.texture!==n)&&(M!==r&&(e.activeTexture(r),M=r),e.bindTexture(t,n||oe[t]),i.type=t,i.texture=n)},unbindTexture:function(){let t=N[M];t!==void 0&&t.type!==void 0&&(e.bindTexture(t.type,null),t.type=void 0,t.texture=void 0)},compressedTexImage2D:function(){try{e.compressedTexImage2D(...arguments)}catch(e){ni(`WebGLState:`,e)}},compressedTexImage3D:function(){try{e.compressedTexImage3D(...arguments)}catch(e){ni(`WebGLState:`,e)}},texImage2D:function(){try{e.texImage2D(...arguments)}catch(e){ni(`WebGLState:`,e)}},texImage3D:function(){try{e.texImage3D(...arguments)}catch(e){ni(`WebGLState:`,e)}},pixelStorei:function(t,n){c[t]!==n&&(e.pixelStorei(t,n),c[t]=n)},getParameter:function(t){return c[t]===void 0?e.getParameter(t):c[t]},updateUBOMapping:function(t,n){let r=o.get(n);r===void 0&&(r=new WeakMap,o.set(n,r));let i=r.get(t);i===void 0&&(i=e.getUniformBlockIndex(n,t.name),e.uniformBlockBinding(n,i,i),r.set(t,i))},uniformBlockBinding:function(t,n,r){let i=o.get(n).get(t);a[i]!==r&&(e.bindBufferBase(e.UNIFORM_BUFFER,i,r),a[i]=r)},texStorage2D:function(){try{e.texStorage2D(...arguments)}catch(e){ni(`WebGLState:`,e)}},texStorage3D:function(){try{e.texStorage3D(...arguments)}catch(e){ni(`WebGLState:`,e)}},texSubImage2D:function(){try{e.texSubImage2D(...arguments)}catch(e){ni(`WebGLState:`,e)}},texSubImage3D:function(){try{e.texSubImage3D(...arguments)}catch(e){ni(`WebGLState:`,e)}},compressedTexSubImage2D:function(){try{e.compressedTexSubImage2D(...arguments)}catch(e){ni(`WebGLState:`,e)}},compressedTexSubImage3D:function(){try{e.compressedTexSubImage3D(...arguments)}catch(e){ni(`WebGLState:`,e)}},scissor:function(t){re.equals(t)===!1&&(e.scissor(t.x,t.y,t.z,t.w),re.copy(t))},viewport:function(t){ie.equals(t)===!1&&(e.viewport(t.x,t.y,t.z,t.w),ie.copy(t))},reset:function(){e.disable(e.BLEND),e.disable(e.CULL_FACE),e.disable(e.DEPTH_TEST),e.disable(e.POLYGON_OFFSET_FILL),e.disable(e.SCISSOR_TEST),e.disable(e.STENCIL_TEST),e.disable(e.SAMPLE_ALPHA_TO_COVERAGE),e.blendEquation(e.FUNC_ADD),e.blendFunc(e.ONE,e.ZERO),e.blendFuncSeparate(e.ONE,e.ZERO,e.ONE,e.ZERO),e.blendColor(0,0,0,0),e.colorMask(!0,!0,!0,!0),e.clearColor(0,0,0,0),e.depthMask(!0),e.depthFunc(e.LESS),r.setReversed(!1),e.clearDepth(1),e.stencilMask(0xffffffff),e.stencilFunc(e.ALWAYS,0,0xffffffff),e.stencilOp(e.KEEP,e.KEEP,e.KEEP),e.clearStencil(0),e.cullFace(e.BACK),e.frontFace(e.CCW),e.polygonOffset(0,0),e.activeTexture(e.TEXTURE0),e.bindFramebuffer(e.FRAMEBUFFER,null),e.bindFramebuffer(e.DRAW_FRAMEBUFFER,null),e.bindFramebuffer(e.READ_FRAMEBUFFER,null),e.useProgram(null),e.lineWidth(1),e.scissor(0,0,e.canvas.width,e.canvas.height),e.viewport(0,0,e.canvas.width,e.canvas.height),e.pixelStorei(e.PACK_ALIGNMENT,4),e.pixelStorei(e.UNPACK_ALIGNMENT,4),e.pixelStorei(e.UNPACK_FLIP_Y_WEBGL,!1),e.pixelStorei(e.UNPACK_PREMULTIPLY_ALPHA_WEBGL,!1),e.pixelStorei(e.UNPACK_COLORSPACE_CONVERSION_WEBGL,e.BROWSER_DEFAULT_WEBGL),e.pixelStorei(e.PACK_ROW_LENGTH,0),e.pixelStorei(e.PACK_SKIP_PIXELS,0),e.pixelStorei(e.PACK_SKIP_ROWS,0),e.pixelStorei(e.UNPACK_ROW_LENGTH,0),e.pixelStorei(e.UNPACK_IMAGE_HEIGHT,0),e.pixelStorei(e.UNPACK_SKIP_PIXELS,0),e.pixelStorei(e.UNPACK_SKIP_ROWS,0),e.pixelStorei(e.UNPACK_SKIP_IMAGES,0),s={},c={},M=null,N={},l={},a={},u=new WeakMap,d=[],f=null,p=!1,m=null,h=null,g=null,_=null,v=null,y=null,b=null,x=new R(0,0,0),S=0,C=!1,w=null,T=null,E=null,D=null,O=null,re.set(0,0,e.canvas.width,e.canvas.height),ie.set(0,0,e.canvas.width,e.canvas.height),n.reset(),r.reset(),i.reset()}}}function dp(e,t,n,r,i,a,o){let s=t.has(`WEBGL_multisampled_render_to_texture`)?t.get(`WEBGL_multisampled_render_to_texture`):null,c=typeof navigator>`u`?!1:/OculusBrowser/g.test(navigator.userAgent),l=new gt,u=new WeakMap,d=new Set,f,p=new WeakMap,m=new Set,h=new FinalizationRegistry(e=>m.delete(e)),g=!1;try{g=typeof OffscreenCanvas<`u`&&new OffscreenCanvas(1,1).getContext(`2d`)!==null}catch{}function _(e,t){return g?new OffscreenCanvas(e,t):ti(`canvas`)}function v(e,t,n){let r=1,i=pe(e);if((i.width>n||i.height>n)&&(r=n/Math.max(i.width,i.height)),r<1){if(typeof HTMLImageElement<`u`&&e instanceof HTMLImageElement||typeof HTMLCanvasElement<`u`&&e instanceof HTMLCanvasElement||typeof ImageBitmap<`u`&&e instanceof ImageBitmap||typeof VideoFrame<`u`&&e instanceof VideoFrame){let n=Math.floor(r*i.width),a=Math.floor(r*i.height);f===void 0&&(f=_(n,a));let o=t?_(n,a):f;return o.width=n,o.height=a,o.getContext(`2d`).drawImage(e,0,0,n,a),li(`WebGLRenderer: Texture has been resized from (`+i.width+`x`+i.height+`) to (`+n+`x`+a+`).`),o}return`data`in e&&li(`WebGLRenderer: Image in DataTexture is too big (`+i.width+`x`+i.height+`).`),e}return e}function y(e){return e.type===1015&&(t.has(`OES_texture_float_linear`)===!1||t.has(`EXT_color_buffer_float`)===!1)?!1:e.generateMipmaps}function b(t){e.generateMipmap(t)}function x(t){return t.isWebGLCubeRenderTarget?e.TEXTURE_CUBE_MAP:t.isWebGL3DRenderTarget?e.TEXTURE_3D:t.isWebGLArrayRenderTarget||t.isCompressedArrayTexture?e.TEXTURE_2D_ARRAY:e.TEXTURE_2D}function S(n,r,i,a,o,s=!1){if(n!==null){if(e[n]!==void 0)return e[n];li(`WebGLRenderer: Attempt to use non-existing WebGL internal format '`+n+`'`)}let c;a&&((c=t.get(`EXT_texture_norm16`))||li(`WebGLRenderer: Unable to use normalized textures without EXT_texture_norm16 extension`));let l=r;if(r===e.RED&&(i===e.FLOAT&&(l=e.R32F),i===e.HALF_FLOAT&&(l=e.R16F),i===e.UNSIGNED_BYTE&&(l=e.R8),i===e.UNSIGNED_SHORT&&c&&(l=c.R16_EXT),i===e.SHORT&&c&&(l=c.R16_SNORM_EXT)),r===e.RED_INTEGER&&(i===e.UNSIGNED_BYTE&&(l=e.R8UI),i===e.UNSIGNED_SHORT&&(l=e.R16UI),i===e.UNSIGNED_INT&&(l=e.R32UI),i===e.BYTE&&(l=e.R8I),i===e.SHORT&&(l=e.R16I),i===e.INT&&(l=e.R32I)),r===e.RG&&(i===e.FLOAT&&(l=e.RG32F),i===e.HALF_FLOAT&&(l=e.RG16F),i===e.UNSIGNED_BYTE&&(l=e.RG8),i===e.UNSIGNED_SHORT&&c&&(l=c.RG16_EXT),i===e.SHORT&&c&&(l=c.RG16_SNORM_EXT)),r===e.RG_INTEGER&&(i===e.UNSIGNED_BYTE&&(l=e.RG8UI),i===e.UNSIGNED_SHORT&&(l=e.RG16UI),i===e.UNSIGNED_INT&&(l=e.RG32UI),i===e.BYTE&&(l=e.RG8I),i===e.SHORT&&(l=e.RG16I),i===e.INT&&(l=e.RG32I)),r===e.RGB_INTEGER&&(i===e.UNSIGNED_BYTE&&(l=e.RGB8UI),i===e.UNSIGNED_SHORT&&(l=e.RGB16UI),i===e.UNSIGNED_INT&&(l=e.RGB32UI),i===e.BYTE&&(l=e.RGB8I),i===e.SHORT&&(l=e.RGB16I),i===e.INT&&(l=e.RGB32I)),r===e.RGBA_INTEGER&&(i===e.UNSIGNED_BYTE&&(l=e.RGBA8UI),i===e.UNSIGNED_SHORT&&(l=e.RGBA16UI),i===e.UNSIGNED_INT&&(l=e.RGBA32UI),i===e.BYTE&&(l=e.RGBA8I),i===e.SHORT&&(l=e.RGBA16I),i===e.INT&&(l=e.RGBA32I)),r===e.RGB&&(i===e.UNSIGNED_SHORT&&c&&(l=c.RGB16_EXT),i===e.SHORT&&c&&(l=c.RGB16_SNORM_EXT),i===e.UNSIGNED_INT_5_9_9_9_REV&&(l=e.RGB9_E5),i===e.UNSIGNED_INT_10F_11F_11F_REV&&(l=e.R11F_G11F_B10F)),r===e.RGBA){let t=s?vn:yo.getTransfer(o);i===e.FLOAT&&(l=e.RGBA32F),i===e.HALF_FLOAT&&(l=e.RGBA16F),i===e.UNSIGNED_BYTE&&(l=t===`srgb`?e.SRGB8_ALPHA8:e.RGBA8),i===e.UNSIGNED_SHORT&&c&&(l=c.RGBA16_EXT),i===e.SHORT&&c&&(l=c.RGBA16_SNORM_EXT),i===e.UNSIGNED_SHORT_4_4_4_4&&(l=e.RGBA4),i===e.UNSIGNED_SHORT_5_5_5_1&&(l=e.RGB5_A1)}return(l===e.R16F||l===e.R32F||l===e.RG16F||l===e.RG32F||l===e.RGBA16F||l===e.RGBA32F)&&t.get(`EXT_color_buffer_float`),l}function C(t,n){let r;return t?n===null||n===1014||n===1020?r=e.DEPTH24_STENCIL8:n===1015?r=e.DEPTH32F_STENCIL8:n===1012&&(r=e.DEPTH24_STENCIL8,li(`DepthTexture: 16 bit depth attachment is not supported with stencil. Using 24-bit attachment.`)):n===null||n===1014||n===1020?r=e.DEPTH_COMPONENT24:n===1015?r=e.DEPTH_COMPONENT32F:n===1012&&(r=e.DEPTH_COMPONENT16),r}function w(e,t){return y(e)===!0||e.isFramebufferTexture&&e.minFilter!==1003&&e.minFilter!==1006?Math.log2(Math.max(t.width,t.height))+1:e.mipmaps.length>0?e.mipmaps.length:e.isCompressedTexture&&Array.isArray(e.image)?t.mipmaps.length:1}function T(e){let t=new WeakRef(e);r.get(e).__ref=t,m.add(t),h.register(e,t,t)}function E(e){let t=r.get(e).__ref;t!==void 0&&(m.delete(t),h.unregister(t))}function D(e){ee(e.target)}function O(e){k(e.target)}function ee(e){e.removeEventListener(`dispose`,D),E(e),function(e){let t=r.get(e);if(t.__webglInit===void 0)return;let n=e.source,i=p.get(n);if(i){let r=i[t.__cacheKey];r.usedTimes--,r.usedTimes===0&&A(e),Object.keys(i).length===0&&p.delete(n)}r.remove(e)}(e),e.isVideoTexture&&u.delete(e),e.isHTMLTexture&&d.delete(e)}function k(t){t.removeEventListener(`dispose`,O),E(t),function(t){let n=r.get(t);n.__depthDisposeCallback&&n.__depthDisposeCallback();let i=t.depthTexture;if(i&&i.renderTarget===t&&ee(i),t.isWebGLCubeRenderTarget)for(let t=0;t<6;t++){if(Array.isArray(n.__webglFramebuffer[t]))for(let r=0;r<n.__webglFramebuffer[t].length;r++)e.deleteFramebuffer(n.__webglFramebuffer[t][r]);else e.deleteFramebuffer(n.__webglFramebuffer[t]);n.__webglDepthbuffer&&e.deleteRenderbuffer(n.__webglDepthbuffer[t])}else{if(Array.isArray(n.__webglFramebuffer))for(let t=0;t<n.__webglFramebuffer.length;t++)e.deleteFramebuffer(n.__webglFramebuffer[t]);else e.deleteFramebuffer(n.__webglFramebuffer);if(n.__webglDepthbuffer&&e.deleteRenderbuffer(n.__webglDepthbuffer),n.__webglMultisampledFramebuffer&&e.deleteFramebuffer(n.__webglMultisampledFramebuffer),n.__webglColorRenderbuffer)for(let t=0;t<n.__webglColorRenderbuffer.length;t++)n.__webglColorRenderbuffer[t]&&e.deleteRenderbuffer(n.__webglColorRenderbuffer[t]);n.__webglDepthRenderbuffer&&e.deleteRenderbuffer(n.__webglDepthRenderbuffer)}let a=t.textures;for(let t=0,n=a.length;t<n;t++){let n=r.get(a[t]);n.__webglTexture&&(e.deleteTexture(n.__webglTexture),o.memory.textures--),r.remove(a[t])}r.remove(t)}(t)}function A(t){let n=r.get(t);e.deleteTexture(n.__webglTexture);let i=t.source,a=p.get(i);delete a[n.__cacheKey],o.memory.textures--}let j=0;function M(t,i){let a=r.get(t);if(t.isVideoTexture&&function(e){let t=o.render.frame;u.get(e)!==t&&(u.set(e,t),e.update())}(t),t.isRenderTargetTexture===!1&&t.isExternalTexture!==!0&&t.version>0&&a.__version!==t.version){let e=t.image;if(e===null)li(`WebGLRenderer: Texture marked for update but no image data found.`);else if(e.complete===!1)li(`WebGLRenderer: Texture marked for update but image is incomplete`);else{se(a,t,i);return}}else t.isExternalTexture&&(a.__webglTexture=t.sourceTexture?t.sourceTexture:null);n.bindTexture(e.TEXTURE_2D,a.__webglTexture,e.TEXTURE0+i)}function N(t,o){let s=r.get(t);t.version>0&&s.__version!==t.version?function(t,o,s){if(o.image.length!==6)return;let c=ae(t,o),l=o.source;n.bindTexture(e.TEXTURE_CUBE_MAP,t.__webglTexture,e.TEXTURE0+s);let u=r.get(l);if(l.version!==u.__version||c===!0){n.activeTexture(e.TEXTURE0+s);let t=yo.getPrimaries(yo.workingColorSpace),r=o.colorSpace===``?null:yo.getPrimaries(o.colorSpace),d=o.colorSpace===``||t===r?e.NONE:e.BROWSER_DEFAULT_WEBGL;n.pixelStorei(e.UNPACK_FLIP_Y_WEBGL,o.flipY),n.pixelStorei(e.UNPACK_PREMULTIPLY_ALPHA_WEBGL,o.premultiplyAlpha),n.pixelStorei(e.UNPACK_ALIGNMENT,o.unpackAlignment),n.pixelStorei(e.UNPACK_COLORSPACE_CONVERSION_WEBGL,d);let f=o.isCompressedTexture||o.image[0].isCompressedTexture,p=o.image[0]&&o.image[0].isDataTexture,m=[];for(let e=0;e<6;e++)!f&&!p?m[e]=v(o.image[e],!0,i.maxCubemapSize):m[e]=p?o.image[e].image:o.image[e],m[e]=fe(o,m[e]);let h=m[0],g=a.convert(o.format,o.colorSpace),_=a.convert(o.type),x=S(o.internalFormat,g,_,o.normalized,o.colorSpace),T=o.isVideoTexture!==!0,E=u.__version===void 0||c===!0,D=l.dataReady,O=w(o,h),ee;if(ie(e.TEXTURE_CUBE_MAP,o),o.isDepthTexture){if(x=C(o.format===rr,o.type),E){if(T)n.texStorage2D(e.TEXTURE_CUBE_MAP,1,x,h.width,h.height);else for(let t=0;t<6;t++)n.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,0,x,h.width,h.height,0,g,_,null)}}else if(f){T&&E&&n.texStorage2D(e.TEXTURE_CUBE_MAP,O,x,h.width,h.height);for(let t=0;t<6;t++){ee=m[t].mipmaps;for(let r=0;r<ee.length;r++){let i=ee[r];o.format===1023?T?D&&n.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,r,0,0,i.width,i.height,g,_,i.data):n.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,r,x,i.width,i.height,0,g,_,i.data):g===null?li(`WebGLRenderer: Attempt to load unsupported compressed texture format in .setTextureCube()`):T?D&&n.compressedTexSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,r,0,0,i.width,i.height,g,i.data):n.compressedTexImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,r,x,i.width,i.height,0,i.data)}}}else{if(ee=o.mipmaps,T&&E){ee.length>0&&O++;let t=pe(m[0]);n.texStorage2D(e.TEXTURE_CUBE_MAP,O,x,t.width,t.height)}for(let t=0;t<6;t++)if(p){T?D&&n.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,0,0,0,m[t].width,m[t].height,g,_,m[t].data):n.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,0,x,m[t].width,m[t].height,0,g,_,m[t].data);for(let r=0;r<ee.length;r++){let i=ee[r].image[t].image;T?D&&n.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,r+1,0,0,i.width,i.height,g,_,i.data):n.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,r+1,x,i.width,i.height,0,g,_,i.data)}}else{T?D&&n.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,0,0,0,g,_,m[t]):n.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,0,x,g,_,m[t]);for(let r=0;r<ee.length;r++){let i=ee[r];T?D&&n.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,r+1,0,0,g,_,i.image[t]):n.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+t,r+1,x,g,_,i.image[t])}}}y(o)&&o.mipmapsAutoUpdate===!0&&b(e.TEXTURE_CUBE_MAP),u.__version=l.version,o.onUpdate&&o.onUpdate(o)}t.__version=o.version}(s,t,o):n.bindTexture(e.TEXTURE_CUBE_MAP,s.__webglTexture,e.TEXTURE0+o)}let te={[xr]:e.REPEAT,[as]:e.CLAMP_TO_EDGE,[Tn]:e.MIRRORED_REPEAT},ne={[B]:e.NEAREST,[tn]:e.NEAREST_MIPMAP_NEAREST,[Ce]:e.NEAREST_MIPMAP_LINEAR,[ca]:e.LINEAR,[gn]:e.LINEAR_MIPMAP_NEAREST,[lo]:e.LINEAR_MIPMAP_LINEAR},re={512:e.NEVER,519:e.ALWAYS,513:e.LESS,515:e.LEQUAL,514:e.EQUAL,518:e.GEQUAL,516:e.GREATER,517:e.NOTEQUAL};function ie(n,a){let o=a.magFilter,s=a.minFilter;if(a.type===1015&&a.format!==1026&&a.format!==1027&&t.has(`OES_texture_float_linear`)===!1&&((o!==1003||s!==1003&&s!==1004)&&ui(`WebGLRenderer: Unable to use linear filtering with floating point textures. OES_texture_float_linear not supported on this device. Falling back to nearest filtering.`),o=B,s=s!==1003&&s!==1006&&a.mipmaps.length>0?tn:B),e.texParameteri(n,e.TEXTURE_WRAP_S,te[a.wrapS]),e.texParameteri(n,e.TEXTURE_WRAP_T,te[a.wrapT]),(n===e.TEXTURE_3D||n===e.TEXTURE_2D_ARRAY)&&e.texParameteri(n,e.TEXTURE_WRAP_R,te[a.wrapR]),e.texParameteri(n,e.TEXTURE_MAG_FILTER,ne[o]),e.texParameteri(n,e.TEXTURE_MIN_FILTER,ne[s]),a.compareFunction&&(e.texParameteri(n,e.TEXTURE_COMPARE_MODE,e.COMPARE_REF_TO_TEXTURE),e.texParameteri(n,e.TEXTURE_COMPARE_FUNC,re[a.compareFunction])),t.has(`EXT_texture_filter_anisotropic`)===!0){if(a.magFilter===1003||a.minFilter!==1005&&a.minFilter!==1008||a.type===1015&&t.has(`OES_texture_float_linear`)===!1)return;if(a.anisotropy>1||r.get(a).__currentAnisotropy){let o=t.get(`EXT_texture_filter_anisotropic`);e.texParameterf(n,o.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(a.anisotropy,i.getMaxAnisotropy())),r.get(a).__currentAnisotropy=a.anisotropy}}}function ae(t,n){let r=!1;t.__webglInit===void 0&&(t.__webglInit=!0,n.addEventListener(`dispose`,D),T(n));let i=n.source,a=p.get(i);a===void 0&&(a={},p.set(i,a));let s=function(e){let t=[];return t.push(e.wrapS),t.push(e.wrapT),t.push(e.wrapR||0),t.push(e.magFilter),t.push(e.minFilter),t.push(e.anisotropy),t.push(e.internalFormat),t.push(e.format),t.push(e.type),t.push(e.generateMipmaps),t.push(e.mipmapsAutoUpdate),t.push(e.premultiplyAlpha),t.push(e.flipY),t.push(e.unpackAlignment),t.push(e.colorSpace),t.join()}(n);if(s!==t.__cacheKey){a[s]===void 0&&(a[s]={texture:e.createTexture(),usedTimes:0},o.memory.textures++,r=!0),a[s].usedTimes++;let i=a[t.__cacheKey];i!==void 0&&(a[t.__cacheKey].usedTimes--,i.usedTimes===0&&A(n)),t.__cacheKey=s,t.__webglTexture=a[s].texture}return r}function oe(e,t,n){return Math.floor(Math.floor(e/n)/t)}function se(t,o,s){let c=e.TEXTURE_2D;(o.isDataArrayTexture||o.isCompressedArrayTexture)&&(c=e.TEXTURE_2D_ARRAY),o.isData3DTexture&&(c=e.TEXTURE_3D);let l=ae(t,o),u=o.source;n.bindTexture(c,t.__webglTexture,e.TEXTURE0+s);let f=r.get(u);if(u.version!==f.__version||l===!0){if(n.activeTexture(e.TEXTURE0+s),!(typeof ImageBitmap<`u`&&o.image instanceof ImageBitmap)){let t=yo.getPrimaries(yo.workingColorSpace),r=o.colorSpace===``?null:yo.getPrimaries(o.colorSpace),i=o.colorSpace===``||t===r?e.NONE:e.BROWSER_DEFAULT_WEBGL;n.pixelStorei(e.UNPACK_FLIP_Y_WEBGL,o.flipY),n.pixelStorei(e.UNPACK_PREMULTIPLY_ALPHA_WEBGL,o.premultiplyAlpha),n.pixelStorei(e.UNPACK_COLORSPACE_CONVERSION_WEBGL,i)}n.pixelStorei(e.UNPACK_ALIGNMENT,o.unpackAlignment);let r=v(o.image,!1,i.maxTextureSize);r=fe(o,r);let p=a.convert(o.format,o.colorSpace),m=a.convert(o.type),h=S(o.internalFormat,p,m,o.normalized,o.colorSpace,o.isVideoTexture);ie(c,o);let g,_=o.mipmaps,x=o.isVideoTexture!==!0,T=f.__version===void 0||l===!0,E=u.dataReady,D=w(o,r);if(o.isDepthTexture)h=C(o.format===rr,o.type),T&&(x?n.texStorage2D(e.TEXTURE_2D,1,h,r.width,r.height):n.texImage2D(e.TEXTURE_2D,0,h,r.width,r.height,0,p,m,null));else if(o.isDataTexture){if(_.length>0){x&&T&&n.texStorage2D(e.TEXTURE_2D,D,h,_[0].width,_[0].height);for(let t=0,r=_.length;t<r;t++)g=_[t],x?E&&n.texSubImage2D(e.TEXTURE_2D,t,0,0,g.width,g.height,p,m,g.data):n.texImage2D(e.TEXTURE_2D,t,h,g.width,g.height,0,p,m,g.data);o.generateMipmaps=!1}else x?(T&&n.texStorage2D(e.TEXTURE_2D,D,h,r.width,r.height),E&&function(t,r,i,a){let o=t.updateRanges;if(o.length===0)n.texSubImage2D(e.TEXTURE_2D,0,0,0,r.width,r.height,i,a,r.data);else{o.sort((e,t)=>e.start-t.start);let s=0;for(let e=1;e<o.length;e++){let t=o[s],n=o[e],i=t.start+t.count,a=oe(n.start,r.width,4),c=oe(t.start,r.width,4);n.start<=i+1&&a===c&&oe(n.start+n.count-1,r.width,4)===a?t.count=Math.max(t.count,n.start+n.count-t.start):(++s,o[s]=n)}o.length=s+1;let c=n.getParameter(e.UNPACK_ROW_LENGTH),l=n.getParameter(e.UNPACK_SKIP_PIXELS),u=n.getParameter(e.UNPACK_SKIP_ROWS);n.pixelStorei(e.UNPACK_ROW_LENGTH,r.width);for(let t=0,s=o.length;t<s;t++){let s=o[t],c=Math.floor(s.start/4),l=Math.ceil(s.count/4),u=c%r.width,d=Math.floor(c/r.width);n.pixelStorei(e.UNPACK_SKIP_PIXELS,u),n.pixelStorei(e.UNPACK_SKIP_ROWS,d),n.texSubImage2D(e.TEXTURE_2D,0,u,d,l,1,i,a,r.data)}t.clearUpdateRanges(),n.pixelStorei(e.UNPACK_ROW_LENGTH,c),n.pixelStorei(e.UNPACK_SKIP_PIXELS,l),n.pixelStorei(e.UNPACK_SKIP_ROWS,u)}}(o,r,p,m)):n.texImage2D(e.TEXTURE_2D,0,h,r.width,r.height,0,p,m,r.data)}else if(o.isCompressedTexture){if(o.isCompressedArrayTexture){x&&T&&n.texStorage3D(e.TEXTURE_2D_ARRAY,D,h,_[0].width,_[0].height,r.depth);for(let t=0,i=_.length;t<i;t++)if(g=_[t],o.format!==1023){if(p!==null){if(x){if(E){if(o.layerUpdates.size>0){let r=ii(g.width,g.height,o.format,o.type);for(let i of o.layerUpdates){let a=g.data.subarray(i*r/g.data.BYTES_PER_ELEMENT,(i+1)*r/g.data.BYTES_PER_ELEMENT);n.compressedTexSubImage3D(e.TEXTURE_2D_ARRAY,t,0,0,i,g.width,g.height,1,p,a)}}else n.compressedTexSubImage3D(e.TEXTURE_2D_ARRAY,t,0,0,0,g.width,g.height,r.depth,p,g.data)}}else n.compressedTexImage3D(e.TEXTURE_2D_ARRAY,t,h,g.width,g.height,r.depth,0,g.data,0,0)}else li(`WebGLRenderer: Attempt to load unsupported compressed texture format in .uploadTexture()`)}else x?E&&n.texSubImage3D(e.TEXTURE_2D_ARRAY,t,0,0,0,g.width,g.height,r.depth,p,m,g.data):n.texImage3D(e.TEXTURE_2D_ARRAY,t,h,g.width,g.height,r.depth,0,p,m,g.data);o.layerUpdates.size>0&&o.clearLayerUpdates()}else{x&&T&&n.texStorage2D(e.TEXTURE_2D,D,h,_[0].width,_[0].height);for(let t=0,r=_.length;t<r;t++)g=_[t],o.format===1023?x?E&&n.texSubImage2D(e.TEXTURE_2D,t,0,0,g.width,g.height,p,m,g.data):n.texImage2D(e.TEXTURE_2D,t,h,g.width,g.height,0,p,m,g.data):p===null?li(`WebGLRenderer: Attempt to load unsupported compressed texture format in .uploadTexture()`):x?E&&n.compressedTexSubImage2D(e.TEXTURE_2D,t,0,0,g.width,g.height,p,g.data):n.compressedTexImage2D(e.TEXTURE_2D,t,h,g.width,g.height,0,g.data)}}else if(o.isDataArrayTexture){if(x){if(T&&n.texStorage3D(e.TEXTURE_2D_ARRAY,D,h,r.width,r.height,r.depth),E){if(o.layerUpdates.size>0){let t=ii(r.width,r.height,o.format,o.type);for(let i of o.layerUpdates){let a=r.data.subarray(i*t/r.data.BYTES_PER_ELEMENT,(i+1)*t/r.data.BYTES_PER_ELEMENT);n.texSubImage3D(e.TEXTURE_2D_ARRAY,0,0,0,i,r.width,r.height,1,p,m,a)}o.clearLayerUpdates()}else n.texSubImage3D(e.TEXTURE_2D_ARRAY,0,0,0,0,r.width,r.height,r.depth,p,m,r.data)}}else n.texImage3D(e.TEXTURE_2D_ARRAY,0,h,r.width,r.height,r.depth,0,p,m,r.data)}else if(o.isData3DTexture)x?(T&&n.texStorage3D(e.TEXTURE_3D,D,h,r.width,r.height,r.depth),E&&n.texSubImage3D(e.TEXTURE_3D,0,0,0,0,r.width,r.height,r.depth,p,m,r.data)):n.texImage3D(e.TEXTURE_3D,0,h,r.width,r.height,r.depth,0,p,m,r.data);else if(o.isFramebufferTexture){if(T){if(x)n.texStorage2D(e.TEXTURE_2D,D,h,r.width,r.height);else{let t=r.width,i=r.height;for(let r=0;r<D;r++)n.texImage2D(e.TEXTURE_2D,r,h,t,i,0,p,m,null),t>>=1,i>>=1}}}else if(o.isHTMLTexture){if(typeof e.texElementSubImage2D==`function`){let i=e.canvas,a;if(i.getAttribute(`content`)!==`drawable`&&i.setAttribute(`content`,`drawable`),r.hasAttribute(`drawable`)||r.setAttribute(`drawable`,``),r.parentNode!==i){i.appendChild(r),d.add(o),i.onpaint=e=>{let t=e.changedElements;for(let e of d)t.includes(e.image)&&(e.needsUpdate=!0)},i.requestPaint();return}try{a=i.getElementImageDefaultSize(r)}catch(e){if(e.name!==`InvalidStateError`)throw e;i.requestPaint();return}let s=Math.ceil(a.width),c=Math.ceil(a.height);if(s===0||c===0)return;(T||t.__width!==s||t.__height!==c)&&(n.texImage2D(e.TEXTURE_2D,0,e.RGBA8,s,c,0,e.RGBA,e.UNSIGNED_BYTE,null),t.__width=s,t.__height=c),e.texElementSubImage2D(e.TEXTURE_2D,0,0,0,r,{width:s,height:c}),e.texParameteri(e.TEXTURE_2D,e.TEXTURE_MIN_FILTER,e.LINEAR),e.texParameteri(e.TEXTURE_2D,e.TEXTURE_WRAP_S,e.CLAMP_TO_EDGE),e.texParameteri(e.TEXTURE_2D,e.TEXTURE_WRAP_T,e.CLAMP_TO_EDGE)}}else if(_.length>0){if(x&&T){let t=pe(_[0]);n.texStorage2D(e.TEXTURE_2D,D,h,t.width,t.height)}for(let t=0,r=_.length;t<r;t++)g=_[t],x?E&&n.texSubImage2D(e.TEXTURE_2D,t,0,0,p,m,g):n.texImage2D(e.TEXTURE_2D,t,h,p,m,g);o.generateMipmaps=!1}else if(x){if(T){let t=pe(r);n.texStorage2D(e.TEXTURE_2D,D,h,t.width,t.height)}E&&n.texSubImage2D(e.TEXTURE_2D,0,0,0,p,m,r)}else n.texImage2D(e.TEXTURE_2D,0,h,p,m,r);y(o)&&o.mipmapsAutoUpdate===!0&&b(c),f.__version=u.version,o.onUpdate&&o.onUpdate(o)}t.__version=o.version}function P(t,i,o,c,l,u){let d=a.convert(o.format,o.colorSpace),f=a.convert(o.type),p=S(o.internalFormat,d,f,o.normalized,o.colorSpace),m=r.get(i),h=r.get(o);if(h.__renderTarget=i,!m.__hasExternalTextures){let t=Math.max(1,i.width>>u),r=Math.max(1,i.height>>u);l===e.TEXTURE_3D||l===e.TEXTURE_2D_ARRAY?n.texImage3D(l,u,p,t,r,i.depth,0,d,f,null):n.texImage2D(l,u,p,t,r,0,d,f,null)}n.bindFramebuffer(e.FRAMEBUFFER,t),de(i)?s.framebufferTexture2DMultisampleEXT(e.FRAMEBUFFER,c,l,h.__webglTexture,0,I(i)):(l===e.TEXTURE_2D||l>=e.TEXTURE_CUBE_MAP_POSITIVE_X&&l<=e.TEXTURE_CUBE_MAP_NEGATIVE_Z)&&e.framebufferTexture2D(e.FRAMEBUFFER,c,l,h.__webglTexture,u),n.bindFramebuffer(e.FRAMEBUFFER,null)}function ce(t,n,r){if(e.bindRenderbuffer(e.RENDERBUFFER,t),n.depthBuffer){let i=n.depthTexture,a=i&&i.isDepthTexture?i.type:null,o=C(n.stencilBuffer,a),c=n.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT;de(n)?s.renderbufferStorageMultisampleEXT(e.RENDERBUFFER,I(n),o,n.width,n.height):r?e.renderbufferStorageMultisample(e.RENDERBUFFER,I(n),o,n.width,n.height):e.renderbufferStorage(e.RENDERBUFFER,o,n.width,n.height),e.framebufferRenderbuffer(e.FRAMEBUFFER,c,e.RENDERBUFFER,t)}else{let t=n.textures;for(let i=0;i<t.length;i++){let o=t[i],c=a.convert(o.format,o.colorSpace),l=a.convert(o.type),u=S(o.internalFormat,c,l,o.normalized,o.colorSpace);de(n)?s.renderbufferStorageMultisampleEXT(e.RENDERBUFFER,I(n),u,n.width,n.height):r?e.renderbufferStorageMultisample(e.RENDERBUFFER,I(n),u,n.width,n.height):e.renderbufferStorage(e.RENDERBUFFER,u,n.width,n.height)}}e.bindRenderbuffer(e.RENDERBUFFER,null)}function F(t,i,a){let o=i.isWebGLCubeRenderTarget===!0;if(n.bindFramebuffer(e.FRAMEBUFFER,t),!(i.depthTexture&&i.depthTexture.isDepthTexture))throw Error(`THREE.WebGLTextures: renderTarget.depthTexture must be an instance of THREE.DepthTexture.`);let c=r.get(i.depthTexture);c.__renderTarget=i;let l=o?i.depthTexture.image[0]:i.depthTexture.image;c.__webglTexture&&l.width===i.width&&l.height===i.height||(l.width=i.width,l.height=i.height,i.depthTexture.needsUpdate=!0),o?N(i.depthTexture,0):M(i.depthTexture,0);let u=c.__webglTexture,d=I(i),f=o?e.TEXTURE_CUBE_MAP_POSITIVE_X+a:e.TEXTURE_2D,p=i.depthTexture.format===1027?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT;if(i.depthTexture.format===1026)de(i)?s.framebufferTexture2DMultisampleEXT(e.FRAMEBUFFER,p,f,u,0,d):e.framebufferTexture2D(e.FRAMEBUFFER,p,f,u,0);else if(i.depthTexture.format===1027)de(i)?s.framebufferTexture2DMultisampleEXT(e.FRAMEBUFFER,p,f,u,0,d):e.framebufferTexture2D(e.FRAMEBUFFER,p,f,u,0);else throw Error(`THREE.WebGLTextures: Unknown depthTexture format.`)}function le(t){let i=r.get(t),a=t.isWebGLCubeRenderTarget===!0;if(i.__boundDepthTexture!==t.depthTexture){let e=t.depthTexture;if(i.__depthDisposeCallback&&i.__depthDisposeCallback(),e){let t=()=>{delete i.__boundDepthTexture,delete i.__depthDisposeCallback,e.removeEventListener(`dispose`,t)};e.addEventListener(`dispose`,t),i.__depthDisposeCallback=t}i.__boundDepthTexture=e}if(t.depthTexture&&!i.__autoAllocateDepthBuffer){if(a)for(let e=0;e<6;e++)F(i.__webglFramebuffer[e],t,e);else t.texture.mipmaps.length>0?F(i.__webglFramebuffer[0],t,0):F(i.__webglFramebuffer,t,0)}else if(a){i.__webglDepthbuffer=[];for(let r=0;r<6;r++)if(n.bindFramebuffer(e.FRAMEBUFFER,i.__webglFramebuffer[r]),i.__webglDepthbuffer[r]===void 0)i.__webglDepthbuffer[r]=e.createRenderbuffer(),ce(i.__webglDepthbuffer[r],t,!1);else{let n=t.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT,a=i.__webglDepthbuffer[r];e.bindRenderbuffer(e.RENDERBUFFER,a),e.framebufferRenderbuffer(e.FRAMEBUFFER,n,e.RENDERBUFFER,a)}}else if(t.texture.mipmaps.length>0?n.bindFramebuffer(e.FRAMEBUFFER,i.__webglFramebuffer[0]):n.bindFramebuffer(e.FRAMEBUFFER,i.__webglFramebuffer),i.__webglDepthbuffer===void 0)i.__webglDepthbuffer=e.createRenderbuffer(),ce(i.__webglDepthbuffer,t,!1);else{let n=t.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT,r=i.__webglDepthbuffer;e.bindRenderbuffer(e.RENDERBUFFER,r),e.framebufferRenderbuffer(e.FRAMEBUFFER,n,e.RENDERBUFFER,r)}n.bindFramebuffer(e.FRAMEBUFFER,null)}let ue=[];function I(e){return Math.min(i.maxSamples,e.samples)}function de(e){let n=r.get(e);return e.samples>0&&t.has(`WEBGL_multisampled_render_to_texture`)===!0&&n.__useRenderToTexture!==!1}function fe(e,t){let n=e.colorSpace,r=e.format,i=e.type;return e.isCompressedTexture===!0||e.isVideoTexture===!0||n!==`srgb-linear`&&n!==``&&(yo.getTransfer(n)===`srgb`?(r!==1023||i!==1009)&&li(`WebGLTextures: sRGB encoded textures have to use RGBAFormat and UnsignedByteType.`):ni(`WebGLTextures: Unsupported texture color space:`,n)),t}function pe(e){return typeof HTMLImageElement<`u`&&e instanceof HTMLImageElement?(l.width=e.naturalWidth||e.width,l.height=e.naturalHeight||e.height):typeof VideoFrame<`u`&&e instanceof VideoFrame?(l.width=e.displayWidth,l.height=e.displayHeight):(l.width=e.width,l.height=e.height),l}this.allocateTextureUnit=function(){let e=j;return e>=i.maxTextures&&li(`WebGLTextures: Trying to use `+(e+1)+` texture units while this GPU supports only `+i.maxTextures),j+=1,e},this.resetTextureUnits=function(){j=0},this.getTextureUnits=function(){return j},this.setTextureUnits=function(e){j=e},this.setTexture2D=M,this.setTexture2DArray=function(t,i){let a=r.get(t);t.isRenderTargetTexture===!1&&t.version>0&&a.__version!==t.version?se(a,t,i):(t.isExternalTexture&&(a.__webglTexture=t.sourceTexture?t.sourceTexture:null),n.bindTexture(e.TEXTURE_2D_ARRAY,a.__webglTexture,e.TEXTURE0+i))},this.setTexture3D=function(t,i){let a=r.get(t);t.isRenderTargetTexture===!1&&t.version>0&&a.__version!==t.version?se(a,t,i):n.bindTexture(e.TEXTURE_3D,a.__webglTexture,e.TEXTURE0+i)},this.setTextureCube=N,this.rebindTextures=function(t,n,i){let a=r.get(t);n!==void 0&&P(a.__webglFramebuffer,t,t.texture,e.COLOR_ATTACHMENT0,e.TEXTURE_2D,0),i!==void 0&&le(t)},this.setupRenderTarget=function(t){let i=t.texture,s=r.get(t),c=r.get(i);t.addEventListener(`dispose`,O),T(t);let l=t.textures,u=t.isWebGLCubeRenderTarget===!0,d=l.length>1;if(d||(c.__webglTexture===void 0&&(c.__webglTexture=e.createTexture()),c.__version=i.version,o.memory.textures++),u){s.__webglFramebuffer=[];for(let t=0;t<6;t++)if(i.mipmaps.length>0){s.__webglFramebuffer[t]=[];for(let n=0;n<i.mipmaps.length;n++)s.__webglFramebuffer[t][n]=e.createFramebuffer()}else s.__webglFramebuffer[t]=e.createFramebuffer()}else{if(i.mipmaps.length>0){s.__webglFramebuffer=[];for(let t=0;t<i.mipmaps.length;t++)s.__webglFramebuffer[t]=e.createFramebuffer()}else s.__webglFramebuffer=e.createFramebuffer();if(d)for(let t=0,n=l.length;t<n;t++){let n=r.get(l[t]);n.__webglTexture===void 0&&(n.__webglTexture=e.createTexture(),o.memory.textures++)}if(t.samples>0&&de(t)===!1){s.__webglMultisampledFramebuffer=e.createFramebuffer(),s.__webglColorRenderbuffer=[],n.bindFramebuffer(e.FRAMEBUFFER,s.__webglMultisampledFramebuffer);for(let n=0;n<l.length;n++){let r=l[n];s.__webglColorRenderbuffer[n]=e.createRenderbuffer(),e.bindRenderbuffer(e.RENDERBUFFER,s.__webglColorRenderbuffer[n]);let i=a.convert(r.format,r.colorSpace),o=a.convert(r.type),c=S(r.internalFormat,i,o,r.normalized,r.colorSpace,t.isXRRenderTarget===!0),u=I(t);e.renderbufferStorageMultisample(e.RENDERBUFFER,u,c,t.width,t.height),e.framebufferRenderbuffer(e.FRAMEBUFFER,e.COLOR_ATTACHMENT0+n,e.RENDERBUFFER,s.__webglColorRenderbuffer[n])}e.bindRenderbuffer(e.RENDERBUFFER,null),t.depthBuffer&&(s.__webglDepthRenderbuffer=e.createRenderbuffer(),ce(s.__webglDepthRenderbuffer,t,!0)),n.bindFramebuffer(e.FRAMEBUFFER,null)}}if(u){n.bindTexture(e.TEXTURE_CUBE_MAP,c.__webglTexture),ie(e.TEXTURE_CUBE_MAP,i);for(let n=0;n<6;n++)if(i.mipmaps.length>0)for(let r=0;r<i.mipmaps.length;r++)P(s.__webglFramebuffer[n][r],t,i,e.COLOR_ATTACHMENT0,e.TEXTURE_CUBE_MAP_POSITIVE_X+n,r);else P(s.__webglFramebuffer[n],t,i,e.COLOR_ATTACHMENT0,e.TEXTURE_CUBE_MAP_POSITIVE_X+n,0);y(i)?b(e.TEXTURE_CUBE_MAP):i.mipmaps.length>0&&e.texParameteri(e.TEXTURE_CUBE_MAP,e.TEXTURE_MAX_LEVEL,i.mipmaps.length-1),n.unbindTexture()}else if(d){for(let i=0,a=l.length;i<a;i++){let a=l[i],o=r.get(a),c=e.TEXTURE_2D;(t.isWebGL3DRenderTarget||t.isWebGLArrayRenderTarget)&&(c=t.isWebGL3DRenderTarget?e.TEXTURE_3D:e.TEXTURE_2D_ARRAY),n.bindTexture(c,o.__webglTexture),ie(c,a),P(s.__webglFramebuffer,t,a,e.COLOR_ATTACHMENT0+i,c,0),y(a)&&b(c)}n.unbindTexture()}else{let r=e.TEXTURE_2D;if((t.isWebGL3DRenderTarget||t.isWebGLArrayRenderTarget)&&(r=t.isWebGL3DRenderTarget?e.TEXTURE_3D:e.TEXTURE_2D_ARRAY),n.bindTexture(r,c.__webglTexture),ie(r,i),i.mipmaps.length>0)for(let n=0;n<i.mipmaps.length;n++)P(s.__webglFramebuffer[n],t,i,e.COLOR_ATTACHMENT0,r,n);else P(s.__webglFramebuffer,t,i,e.COLOR_ATTACHMENT0,r,0);y(i)?b(r):i.mipmaps.length>0&&e.texParameteri(r,e.TEXTURE_MAX_LEVEL,i.mipmaps.length-1),n.unbindTexture()}t.depthBuffer&&le(t)},this.updateRenderTargetMipmap=function(e){let t=e.textures;for(let i=0,a=t.length;i<a;i++){let a=t[i];if(y(a)&&a.mipmapsAutoUpdate===!0){let t=x(e),i=r.get(a).__webglTexture;n.bindTexture(t,i),b(t),n.unbindTexture()}}},this.updateMultisampleRenderTarget=function(t){if(t.samples>0){if(de(t)===!1){let i=t.textures,a=t.width,o=t.height,s=e.COLOR_BUFFER_BIT,l=t.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT,u=r.get(t),d=i.length>1;if(d)for(let t=0;t<i.length;t++)n.bindFramebuffer(e.FRAMEBUFFER,u.__webglMultisampledFramebuffer),e.framebufferRenderbuffer(e.FRAMEBUFFER,e.COLOR_ATTACHMENT0+t,e.RENDERBUFFER,null),n.bindFramebuffer(e.FRAMEBUFFER,u.__webglFramebuffer),e.framebufferTexture2D(e.DRAW_FRAMEBUFFER,e.COLOR_ATTACHMENT0+t,e.TEXTURE_2D,null,0);n.bindFramebuffer(e.READ_FRAMEBUFFER,u.__webglMultisampledFramebuffer),t.texture.mipmaps.length>0?n.bindFramebuffer(e.DRAW_FRAMEBUFFER,u.__webglFramebuffer[0]):n.bindFramebuffer(e.DRAW_FRAMEBUFFER,u.__webglFramebuffer);for(let n=0;n<i.length;n++){if(t.resolveDepthBuffer&&(t.depthBuffer&&(s|=e.DEPTH_BUFFER_BIT),t.stencilBuffer&&t.resolveStencilBuffer&&(s|=e.STENCIL_BUFFER_BIT)),d){e.framebufferRenderbuffer(e.READ_FRAMEBUFFER,e.COLOR_ATTACHMENT0,e.RENDERBUFFER,u.__webglColorRenderbuffer[n]);let t=r.get(i[n]).__webglTexture;e.framebufferTexture2D(e.DRAW_FRAMEBUFFER,e.COLOR_ATTACHMENT0,e.TEXTURE_2D,t,0)}e.blitFramebuffer(0,0,a,o,0,0,a,o,s,e.NEAREST),c===!0&&(ue.length=0,ue.push(e.COLOR_ATTACHMENT0+n),t.depthBuffer&&t.storeMultisampledDepthBuffer===!1&&ue.push(l),e.invalidateFramebuffer(e.READ_FRAMEBUFFER,ue))}if(n.bindFramebuffer(e.READ_FRAMEBUFFER,null),n.bindFramebuffer(e.DRAW_FRAMEBUFFER,null),d)for(let t=0;t<i.length;t++){n.bindFramebuffer(e.FRAMEBUFFER,u.__webglMultisampledFramebuffer),e.framebufferRenderbuffer(e.FRAMEBUFFER,e.COLOR_ATTACHMENT0+t,e.RENDERBUFFER,u.__webglColorRenderbuffer[t]);let a=r.get(i[t]).__webglTexture;n.bindFramebuffer(e.FRAMEBUFFER,u.__webglFramebuffer),e.framebufferTexture2D(e.DRAW_FRAMEBUFFER,e.COLOR_ATTACHMENT0+t,e.TEXTURE_2D,a,0)}n.bindFramebuffer(e.DRAW_FRAMEBUFFER,u.__webglMultisampledFramebuffer)}else if(t.depthBuffer&&t.storeMultisampledDepthBuffer===!1&&c){let n=t.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT;e.invalidateFramebuffer(e.DRAW_FRAMEBUFFER,[n])}}},this.setupDepthRenderbuffer=le,this.setupFrameBufferTexture=P,this.useMultisampledRTT=de,this.dispose=function(){for(let e of m){let t=e.deref();t!==void 0&&(t.isRenderTarget===!0?k(t):ee(t))}m.clear(),d.clear()}}function fp(e,t){return{convert:function(n,r=``){let i,a=yo.getTransfer(r);if(n===1009)return e.UNSIGNED_BYTE;if(n===1017)return e.UNSIGNED_SHORT_4_4_4_4;if(n===1018)return e.UNSIGNED_SHORT_5_5_5_1;if(n===35902)return e.UNSIGNED_INT_5_9_9_9_REV;if(n===35899)return e.UNSIGNED_INT_10F_11F_11F_REV;if(n===1010)return e.BYTE;if(n===1011)return e.SHORT;if(n===1012)return e.UNSIGNED_SHORT;if(n===1013)return e.INT;if(n===1014)return e.UNSIGNED_INT;if(n===1015)return e.FLOAT;if(n===1016)return e.HALF_FLOAT;if(n===1021)return e.ALPHA;if(n===1022)return e.RGB;if(n===1023)return e.RGBA;if(n===1026)return e.DEPTH_COMPONENT;if(n===1027)return e.DEPTH_STENCIL;if(n===1028)return e.RED;if(n===1029)return e.RED_INTEGER;if(n===1030)return e.RG;if(n===1031)return e.RG_INTEGER;if(n===1033)return e.RGBA_INTEGER;if(n===33776||n===33777||n===33778||n===33779){if(a===`srgb`){if((i=t.get(`WEBGL_compressed_texture_s3tc_srgb`))!==null){if(n===33776)return i.COMPRESSED_SRGB_S3TC_DXT1_EXT;if(n===33777)return i.COMPRESSED_SRGB_ALPHA_S3TC_DXT1_EXT;if(n===33778)return i.COMPRESSED_SRGB_ALPHA_S3TC_DXT3_EXT;if(n===33779)return i.COMPRESSED_SRGB_ALPHA_S3TC_DXT5_EXT}else return null}else if((i=t.get(`WEBGL_compressed_texture_s3tc`))!==null){if(n===33776)return i.COMPRESSED_RGB_S3TC_DXT1_EXT;if(n===33777)return i.COMPRESSED_RGBA_S3TC_DXT1_EXT;if(n===33778)return i.COMPRESSED_RGBA_S3TC_DXT3_EXT;if(n===33779)return i.COMPRESSED_RGBA_S3TC_DXT5_EXT}else return null}if(n===35840||n===35841||n===35842||n===35843){if((i=t.get(`WEBGL_compressed_texture_pvrtc`))!==null){if(n===35840)return i.COMPRESSED_RGB_PVRTC_4BPPV1_IMG;if(n===35841)return i.COMPRESSED_RGB_PVRTC_2BPPV1_IMG;if(n===35842)return i.COMPRESSED_RGBA_PVRTC_4BPPV1_IMG;if(n===35843)return i.COMPRESSED_RGBA_PVRTC_2BPPV1_IMG}else return null}if(n===36196||n===37492||n===37496||n===37488||n===37489||n===37490||n===37491){if((i=t.get(`WEBGL_compressed_texture_etc`))!==null){if(n===36196||n===37492)return a===`srgb`?i.COMPRESSED_SRGB8_ETC2:i.COMPRESSED_RGB8_ETC2;if(n===37496)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ETC2_EAC:i.COMPRESSED_RGBA8_ETC2_EAC;if(n===37488)return i.COMPRESSED_R11_EAC;if(n===37489)return i.COMPRESSED_SIGNED_R11_EAC;if(n===37490)return i.COMPRESSED_RG11_EAC;if(n===37491)return i.COMPRESSED_SIGNED_RG11_EAC}else return null}if(n===37808||n===37809||n===37810||n===37811||n===37812||n===37813||n===37814||n===37815||n===37816||n===37817||n===37818||n===37819||n===37820||n===37821){if((i=t.get(`WEBGL_compressed_texture_astc`))!==null){if(n===37808)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_4x4_KHR:i.COMPRESSED_RGBA_ASTC_4x4_KHR;if(n===37809)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_5x4_KHR:i.COMPRESSED_RGBA_ASTC_5x4_KHR;if(n===37810)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_5x5_KHR:i.COMPRESSED_RGBA_ASTC_5x5_KHR;if(n===37811)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_6x5_KHR:i.COMPRESSED_RGBA_ASTC_6x5_KHR;if(n===37812)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_6x6_KHR:i.COMPRESSED_RGBA_ASTC_6x6_KHR;if(n===37813)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_8x5_KHR:i.COMPRESSED_RGBA_ASTC_8x5_KHR;if(n===37814)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_8x6_KHR:i.COMPRESSED_RGBA_ASTC_8x6_KHR;if(n===37815)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_8x8_KHR:i.COMPRESSED_RGBA_ASTC_8x8_KHR;if(n===37816)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_10x5_KHR:i.COMPRESSED_RGBA_ASTC_10x5_KHR;if(n===37817)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_10x6_KHR:i.COMPRESSED_RGBA_ASTC_10x6_KHR;if(n===37818)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_10x8_KHR:i.COMPRESSED_RGBA_ASTC_10x8_KHR;if(n===37819)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_10x10_KHR:i.COMPRESSED_RGBA_ASTC_10x10_KHR;if(n===37820)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_12x10_KHR:i.COMPRESSED_RGBA_ASTC_12x10_KHR;if(n===37821)return a===`srgb`?i.COMPRESSED_SRGB8_ALPHA8_ASTC_12x12_KHR:i.COMPRESSED_RGBA_ASTC_12x12_KHR}else return null}if(n===36492||n===36494||n===36495){if((i=t.get(`EXT_texture_compression_bptc`))!==null){if(n===36492)return a===`srgb`?i.COMPRESSED_SRGB_ALPHA_BPTC_UNORM_EXT:i.COMPRESSED_RGBA_BPTC_UNORM_EXT;if(n===36494)return i.COMPRESSED_RGB_BPTC_SIGNED_FLOAT_EXT;if(n===36495)return i.COMPRESSED_RGB_BPTC_UNSIGNED_FLOAT_EXT}else return null}if(n===36283||n===36284||n===36285||n===36286){if((i=t.get(`EXT_texture_compression_rgtc`))!==null){if(n===36283)return i.COMPRESSED_RED_RGTC1_EXT;if(n===36284)return i.COMPRESSED_SIGNED_RED_RGTC1_EXT;if(n===36285)return i.COMPRESSED_RED_GREEN_RGTC2_EXT;if(n===36286)return i.COMPRESSED_SIGNED_RED_GREEN_RGTC2_EXT}else return null}return n===1020?e.UNSIGNED_INT_24_8:e[n]===void 0?null:e[n]}}}var pp=`
void main() {

	gl_Position = vec4( position, 1.0 );

}`,mp=`
uniform sampler2DArray depthColor;
uniform float depthWidth;
uniform float depthHeight;

void main() {

	vec2 coord = vec2( gl_FragCoord.x / depthWidth, gl_FragCoord.y / depthHeight );

	if ( coord.x >= 1.0 ) {

		gl_FragDepth = texture( depthColor, vec3( coord.x - 1.0, coord.y, 1 ) ).r;

	} else {

		gl_FragDepth = texture( depthColor, vec3( coord.x, coord.y, 0 ) ).r;

	}

}`,hp=class{constructor(){this.texture=null,this.mesh=null,this.depthNear=0,this.depthFar=0}init(e,t){if(this.texture===null){let n=new Ea(e.texture);(e.depthNear!==t.depthNear||e.depthFar!==t.depthFar)&&(this.depthNear=e.depthNear,this.depthFar=e.depthFar),this.texture=n}}getMesh(e){if(this.texture!==null&&this.mesh===null){let t=e.cameras[0].viewport,n=new ge({vertexShader:pp,fragmentShader:mp,uniforms:{depthColor:{value:this.texture},depthWidth:{value:t.z},depthHeight:{value:t.w}}});this.mesh=new hn(new Tt(20,20),n)}return this.mesh}reset(){this.texture=null,this.mesh=null}getDepthTexture(){return this.texture}},gp=class extends pe{constructor(e,t){super();let n=this,r=null,i=1,a=null,o=`local-floor`,s=1,c=null,l=null,u=null,d=null,f=null,p=null,m=typeof XRWebGLBinding<`u`,h=new hp,g={},_=t.getContextAttributes(),v=null,y=null,b=[],x=[],S=new gt,C=null,w=null,T=new Ci;T.viewport=new pt;let E=new Ci;E.viewport=new pt;let D=[T,E],O=new sn,ee=null,k=null;function A(e){let t=x.indexOf(e.inputSource);if(t===-1)return;let n=b[t];n!==void 0&&(n.update(e.inputSource,e.frame,c||a),n.dispatchEvent({type:e.type,data:e.inputSource}))}function j(){r.removeEventListener(`select`,A),r.removeEventListener(`selectstart`,A),r.removeEventListener(`selectend`,A),r.removeEventListener(`squeeze`,A),r.removeEventListener(`squeezestart`,A),r.removeEventListener(`squeezeend`,A),r.removeEventListener(`end`,j),r.removeEventListener(`inputsourceschange`,M);for(let e=0;e<b.length;e++){let t=x[e];t!==null&&(x[e]=null,b[e].disconnect(t))}ee=null,k=null,h.reset();for(let e in g)delete g[e];if(e.setRenderTarget(v),f=null,d=null,u=null,r=null,y=null,ne.stop(),n.isPresenting=!1,e.setPixelRatio(C),e.setSize(S.width,S.height,!1),w!==null){let e=w.camera;e.fov=w.fov,e.zoom=w.zoom,e.updateProjectionMatrix(),w=null}n.dispatchEvent({type:`sessionend`})}function M(e){for(let t=0;t<e.removed.length;t++){let n=e.removed[t],r=x.indexOf(n);r>=0&&(x[r]=null,b[r].disconnect(n))}for(let t=0;t<e.added.length;t++){let n=e.added[t],r=x.indexOf(n);if(r===-1){for(let e=0;e<b.length;e++)if(e>=x.length){x.push(n),r=e;break}else if(x[e]===null){x[e]=n,r=e;break}if(r===-1)break}let i=b[r];i&&i.connect(n)}}function N(e,t){t===null?e.matrixWorld.copy(e.matrix):e.matrixWorld.multiplyMatrices(t.matrixWorld,e.matrix),e.matrixWorldInverse.copy(e.matrixWorld).invert()}this.cameraAutoUpdate=!0,this.enabled=!1,this.isPresenting=!1,this.getController=function(e){let t=b[e];return t===void 0&&(t=new ln,b[e]=t),t.getTargetRaySpace()},this.getControllerGrip=function(e){let t=b[e];return t===void 0&&(t=new ln,b[e]=t),t.getGripSpace()},this.getHand=function(e){let t=b[e];return t===void 0&&(t=new ln,b[e]=t),t.getHandSpace()},this.setFramebufferScaleFactor=function(e){i=e,n.isPresenting===!0&&li(`WebXRManager: Cannot change framebuffer scale while presenting.`)},this.setReferenceSpaceType=function(e){o=e,n.isPresenting===!0&&li(`WebXRManager: Cannot change reference space type while presenting.`)},this.getReferenceSpace=function(){return c||a},this.setReferenceSpace=function(e){c=e},this.getBaseLayer=function(){return d===null?f:d},this.getBinding=function(){return u===null&&m&&(u=new XRWebGLBinding(r,t)),u},this.getFrame=function(){return p},this.getSession=function(){return r},this.setSession=async function(l){if((r=l)!==null){if(v=e.getRenderTarget(),r.addEventListener(`select`,A),r.addEventListener(`selectstart`,A),r.addEventListener(`selectend`,A),r.addEventListener(`squeeze`,A),r.addEventListener(`squeezestart`,A),r.addEventListener(`squeezeend`,A),r.addEventListener(`end`,j),r.addEventListener(`inputsourceschange`,M),_.xrCompatible!==!0&&await t.makeXRCompatible(),C=e.getPixelRatio(),e.getSize(S),m&&`createProjectionLayer`in XRWebGLBinding.prototype){let n=null,a=null,o=null;_.depth&&(o=_.stencil?t.DEPTH24_STENCIL8:t.DEPTH_COMPONENT24,n=_.stencil?rr:or,a=_.stencil?ye:st);let s={colorFormat:t.RGBA8,depthFormat:o,scaleFactor:i};u=this.getBinding(),d=u.createProjectionLayer(s),r.updateRenderState({layers:[d]}),e.setPixelRatio(1),e.setSize(d.textureWidth,d.textureHeight,!1),y=new cr(d.textureWidth,d.textureHeight,{format:is,type:no,depthTexture:new lr(d.textureWidth,d.textureHeight,a,void 0,void 0,void 0,void 0,void 0,void 0,n),stencilBuffer:_.stencil,colorSpace:e.outputColorSpace,samples:_.antialias?4:0,resolveDepthBuffer:d.ignoreDepthValues===!1,resolveStencilBuffer:d.ignoreDepthValues===!1,storeMultisampledDepthBuffer:d.ignoreDepthValues===!1,storeMultisampledStencilBuffer:d.ignoreDepthValues===!1})}else{let n={antialias:_.antialias,alpha:!0,depth:_.depth,stencil:_.stencil,framebufferScaleFactor:i};f=new XRWebGLLayer(r,t,n),r.updateRenderState({baseLayer:f}),e.setPixelRatio(1),e.setSize(f.framebufferWidth,f.framebufferHeight,!1),y=new cr(f.framebufferWidth,f.framebufferHeight,{format:is,type:no,colorSpace:e.outputColorSpace,stencilBuffer:_.stencil,resolveDepthBuffer:f.ignoreDepthValues===!1,resolveStencilBuffer:f.ignoreDepthValues===!1,storeMultisampledDepthBuffer:f.ignoreDepthValues===!1,storeMultisampledStencilBuffer:f.ignoreDepthValues===!1})}y.isXRRenderTarget=!0,this.setFoveation(s),c=null,a=await r.requestReferenceSpace(o),ne.setContext(r),ne.start(),n.isPresenting=!0,n.dispatchEvent({type:`sessionstart`})}},this.getEnvironmentBlendMode=function(){if(r!==null)return r.environmentBlendMode},this.getDepthTexture=function(){return h.getDepthTexture()},this.updateCamera=function(e){if(r===null)return;let t=e.near,n=e.far;h.texture!==null&&(h.depthNear>0&&(t=h.depthNear),h.depthFar>0&&(n=h.depthFar)),O.near=E.near=T.near=t,O.far=E.far=T.far=n,(ee!==O.near||k!==O.far)&&(r.updateRenderState({depthNear:O.near,depthFar:O.far}),ee=O.near,k=O.far),O.layers.mask=e.layers.mask|6,T.layers.mask=O.layers.mask&-5,E.layers.mask=O.layers.mask&-3;let i=e.parent,a=O.cameras;N(O,i);for(let e=0;e<a.length;e++)N(a[e],i);O.projectionMatrix.copy(T.projectionMatrix),O.projectionMatrixInverse.copy(T.projectionMatrixInverse),w===null&&e.isPerspectiveCamera&&(w={camera:e,fov:e.fov,zoom:e.zoom}),function(e,t,n){n===null?e.matrix.copy(t.matrixWorld):(e.matrix.copy(n.matrixWorld),e.matrix.invert(),e.matrix.multiply(t.matrixWorld)),e.matrix.decompose(e.position,e.quaternion,e.scale),e.updateMatrixWorld(!0),e.projectionMatrix.copy(t.projectionMatrix),e.projectionMatrixInverse.copy(t.projectionMatrixInverse),e.isPerspectiveCamera&&(e.fov=H*2*Math.atan(1/e.projectionMatrix.elements[5]),e.zoom=1)}(e,O,i)},this.getCamera=function(){return O},this.getFoveation=function(){if(d!==null||f!==null)return s},this.setFoveation=function(e){s=e,d!==null&&(d.fixedFoveation=e),f!==null&&f.fixedFoveation!==void 0&&(f.fixedFoveation=e)},this.hasDepthSensing=function(){return h.texture!==null},this.getDepthSensingMesh=function(){return h.getMesh(O)},this.getCameraTexture=function(e){return g[e]};let te=null,ne=new ec;ne.setAnimationLoop(function(t,i){if(l=i.getViewerPose(c||a),p=i,l!==null){let t=l.views;f!==null&&(e.setRenderTargetFramebuffer(y,f.framebuffer),e.setRenderTarget(y));let i=!1;t.length!==O.cameras.length&&(O.cameras.length=0,i=!0);for(let n=0;n<t.length;n++){let r=t[n],a=null;if(f!==null)a=f.getViewport(r);else{let t=u.getViewSubImage(d,r);a=t.viewport,n===0&&(e.setRenderTargetTextures(y,t.colorTexture,t.depthStencilTexture),e.setRenderTarget(y))}let o=D[n];o===void 0&&(o=new Ci,o.layers.enable(n),o.viewport=new pt,D[n]=o),o.matrix.fromArray(r.transform.matrix),o.matrix.decompose(o.position,o.quaternion,o.scale),o.projectionMatrix.fromArray(r.projectionMatrix),o.projectionMatrixInverse.copy(o.projectionMatrix).invert(),o.viewport.set(a.x,a.y,a.width,a.height),n===0&&(O.matrix.copy(o.matrix),O.matrix.decompose(O.position,O.quaternion,O.scale)),i===!0&&O.cameras.push(o)}let a=r.enabledFeatures;if(a&&a.includes(`depth-sensing`)&&r.depthUsage==`gpu-optimized`&&m){u=n.getBinding();let e=u.getDepthInformation(t[0]);e&&e.isValid&&e.texture&&h.init(e,r.renderState)}if(a&&a.includes(`camera-access`)&&m){e.state.unbindTexture(),u=n.getBinding();for(let e=0;e<t.length;e++){let n=t[e].camera;if(n){let e=g[n];e||(e=new Ea,g[n]=e);let t=u.getCameraImage(n);e.sourceTexture=t}}}}for(let e=0;e<b.length;e++){let t=x[e],n=b[e];t!==null&&n!==void 0&&n.update(t,i,c||a)}te&&te(t,i),i.detectedPlanes&&n.dispatchEvent({type:`planesdetected`,data:i}),p=null}),this.setAnimationLoop=function(e){te=e},this.dispose=function(){}}},_p=new xn,vp=new bn;vp.set(-1,0,0,0,1,0,0,0,1);function yp(e,t){function n(e,t){e.matrixAutoUpdate===!0&&e.updateMatrix(),t.value.copy(e.matrix)}function r(e,r){e.opacity.value=r.opacity,r.color&&e.diffuse.value.copy(r.color),r.emissive&&e.emissive.value.copy(r.emissive).multiplyScalar(r.emissiveIntensity),r.map&&(e.map.value=r.map,n(r.map,e.mapTransform)),r.alphaMap&&(e.alphaMap.value=r.alphaMap,n(r.alphaMap,e.alphaMapTransform)),r.bumpMap&&(e.bumpMap.value=r.bumpMap,n(r.bumpMap,e.bumpMapTransform),e.bumpScale.value=r.bumpScale,r.side===1&&(e.bumpScale.value*=-1)),r.normalMap&&(e.normalMap.value=r.normalMap,n(r.normalMap,e.normalMapTransform),e.normalScale.value.copy(r.normalScale),r.side===1&&e.normalScale.value.negate()),r.displacementMap&&(e.displacementMap.value=r.displacementMap,n(r.displacementMap,e.displacementMapTransform),e.displacementScale.value=r.displacementScale,e.displacementBias.value=r.displacementBias),r.emissiveMap&&(e.emissiveMap.value=r.emissiveMap,n(r.emissiveMap,e.emissiveMapTransform)),r.specularMap&&(e.specularMap.value=r.specularMap,n(r.specularMap,e.specularMapTransform)),r.alphaTest>0&&(e.alphaTest.value=r.alphaTest);let i=t.get(r),a=i.envMap,o=i.envMapRotation;a&&(e.envMap.value=a,e.envMapRotation.value.setFromMatrix4(_p.makeRotationFromEuler(o)).transpose(),a.isCubeTexture&&a.isRenderTargetTexture===!1&&e.envMapRotation.value.premultiply(vp),e.reflectivity.value=r.reflectivity,e.ior.value=r.ior,e.refractionRatio.value=r.refractionRatio),r.lightMap&&(e.lightMap.value=r.lightMap,e.lightMapIntensity.value=r.lightMapIntensity,n(r.lightMap,e.lightMapTransform)),r.aoMap&&(e.aoMap.value=r.aoMap,e.aoMapIntensity.value=r.aoMapIntensity,n(r.aoMap,e.aoMapTransform))}return{refreshFogUniforms:function(t,n){n.color.getRGB(t.fogColor.value,ai(e)),n.isFog?(t.fogNear.value=n.near,t.fogFar.value=n.far):n.isFogExp2&&(t.fogDensity.value=n.density)},refreshMaterialUniforms:function(e,i,a,o,s){i.isNodeMaterial?i.uniformsNeedUpdate=!1:i.isMeshBasicMaterial?r(e,i):i.isMeshLambertMaterial?(r(e,i),i.envMap&&(e.envMapIntensity.value=i.envMapIntensity)):i.isMeshToonMaterial?(r(e,i),function(e,t){t.gradientMap&&(e.gradientMap.value=t.gradientMap)}(e,i)):i.isMeshPhongMaterial?(r(e,i),function(e,t){e.specular.value.copy(t.specular),e.shininess.value=Math.max(t.shininess,1e-4)}(e,i),i.envMap&&(e.envMapIntensity.value=i.envMapIntensity)):i.isMeshStandardMaterial?(r(e,i),function(e,t){e.metalness.value=t.metalness,t.metalnessMap&&(e.metalnessMap.value=t.metalnessMap,n(t.metalnessMap,e.metalnessMapTransform)),e.roughness.value=t.roughness,t.roughnessMap&&(e.roughnessMap.value=t.roughnessMap,n(t.roughnessMap,e.roughnessMapTransform)),t.envMap&&(e.envMapIntensity.value=t.envMapIntensity)}(e,i),i.isMeshPhysicalMaterial&&function(e,t,r){e.ior.value=t.ior,t.diffuseRoughness>0&&(e.diffuseRoughness.value=t.diffuseRoughness,t.diffuseRoughnessMap&&(e.diffuseRoughnessMap.value=t.diffuseRoughnessMap,n(t.diffuseRoughnessMap,e.diffuseRoughnessMapTransform))),t.sheen>0&&(e.sheenColor.value.copy(t.sheenColor).multiplyScalar(t.sheen),e.sheenRoughness.value=t.sheenRoughness,t.sheenColorMap&&(e.sheenColorMap.value=t.sheenColorMap,n(t.sheenColorMap,e.sheenColorMapTransform)),t.sheenRoughnessMap&&(e.sheenRoughnessMap.value=t.sheenRoughnessMap,n(t.sheenRoughnessMap,e.sheenRoughnessMapTransform))),t.clearcoat>0&&(e.clearcoat.value=t.clearcoat,e.clearcoatRoughness.value=t.clearcoatRoughness,t.clearcoatMap&&(e.clearcoatMap.value=t.clearcoatMap,n(t.clearcoatMap,e.clearcoatMapTransform)),t.clearcoatRoughnessMap&&(e.clearcoatRoughnessMap.value=t.clearcoatRoughnessMap,n(t.clearcoatRoughnessMap,e.clearcoatRoughnessMapTransform)),t.clearcoatNormalMap&&(e.clearcoatNormalMap.value=t.clearcoatNormalMap,n(t.clearcoatNormalMap,e.clearcoatNormalMapTransform),e.clearcoatNormalScale.value.copy(t.clearcoatNormalScale),t.side===1&&e.clearcoatNormalScale.value.negate())),t.dispersion>0&&(e.dispersion.value=t.dispersion),t.retroreflectivity>0&&(e.retroreflectivity.value=t.retroreflectivity),t.iridescence>0&&(e.iridescence.value=t.iridescence,e.iridescenceIOR.value=t.iridescenceIOR,e.iridescenceThicknessMinimum.value=t.iridescenceThicknessMinimum,e.iridescenceThicknessMaximum.value=t.iridescenceThicknessMaximum,t.iridescenceMap&&(e.iridescenceMap.value=t.iridescenceMap,n(t.iridescenceMap,e.iridescenceMapTransform)),t.iridescenceThicknessMap&&(e.iridescenceThicknessMap.value=t.iridescenceThicknessMap,n(t.iridescenceThicknessMap,e.iridescenceThicknessMapTransform))),t.transmission>0&&(e.transmission.value=t.transmission,e.transmissionSamplerMap.value=r.texture,e.transmissionSamplerSize.value.set(r.width,r.height),t.transmissionMap&&(e.transmissionMap.value=t.transmissionMap,n(t.transmissionMap,e.transmissionMapTransform)),e.thickness.value=t.thickness,t.thicknessMap&&(e.thicknessMap.value=t.thicknessMap,n(t.thicknessMap,e.thicknessMapTransform)),e.attenuationDistance.value=t.attenuationDistance,e.attenuationColor.value.copy(t.attenuationColor)),t.anisotropy>0&&(e.anisotropyVector.value.set(t.anisotropy*Math.cos(t.anisotropyRotation),t.anisotropy*Math.sin(t.anisotropyRotation)),t.anisotropyMap&&(e.anisotropyMap.value=t.anisotropyMap,n(t.anisotropyMap,e.anisotropyMapTransform))),e.specularIntensity.value=t.specularIntensity,e.specularColor.value.copy(t.specularColor),t.specularColorMap&&(e.specularColorMap.value=t.specularColorMap,n(t.specularColorMap,e.specularColorMapTransform)),t.specularIntensityMap&&(e.specularIntensityMap.value=t.specularIntensityMap,n(t.specularIntensityMap,e.specularIntensityMapTransform))}(e,i,s)):i.isMeshMatcapMaterial?(r(e,i),function(e,t){t.matcap&&(e.matcap.value=t.matcap)}(e,i)):i.isMeshDepthMaterial?r(e,i):i.isMeshDistanceMaterial?(r(e,i),function(e,n){let r=t.get(n).light;e.referencePosition.value.setFromMatrixPosition(r.matrixWorld),e.nearDistance.value=r.shadow.camera.near,e.farDistance.value=r.shadow.camera.far}(e,i)):i.isMeshNormalMaterial?r(e,i):i.isLineBasicMaterial?(function(e,t){e.diffuse.value.copy(t.color),e.opacity.value=t.opacity,t.map&&(e.map.value=t.map,n(t.map,e.mapTransform))}(e,i),i.isLineDashedMaterial&&function(e,t){e.dashSize.value=t.dashSize,e.totalSize.value=t.dashSize+t.gapSize,e.scale.value=t.scale}(e,i)):i.isPointsMaterial?function(e,t,r,i){e.diffuse.value.copy(t.color),e.opacity.value=t.opacity,e.size.value=t.size*r,e.scale.value=i*.5,t.map&&(e.map.value=t.map,n(t.map,e.uvTransform)),t.alphaMap&&(e.alphaMap.value=t.alphaMap,n(t.alphaMap,e.alphaMapTransform)),t.alphaTest>0&&(e.alphaTest.value=t.alphaTest)}(e,i,a,o):i.isSpriteMaterial?function(e,t){e.diffuse.value.copy(t.color),e.opacity.value=t.opacity,e.rotation.value=t.rotation,t.map&&(e.map.value=t.map,n(t.map,e.mapTransform)),t.alphaMap&&(e.alphaMap.value=t.alphaMap,n(t.alphaMap,e.alphaMapTransform)),t.alphaTest>0&&(e.alphaTest.value=t.alphaTest)}(e,i):i.isShadowMaterial?(e.color.value.copy(i.color),e.opacity.value=i.opacity):i.isShaderMaterial&&(i.uniformsNeedUpdate=!1)}}}function bp(e,t,n,r){let i={},a={};function o(t,n,r,i){if(function(e,t,n,r){let i=e.value,a=t+`_`+n;if(Array.isArray(i)){r[a]===void 0&&(r[a]=[]);let e=r[a],t=!1;for(let n=0;n<i.length;n++)c(i[n],e,n)===!0&&(t=!0);return t}return c(i,r,a)}(t,n,r,i)===!0){let n=t.__offset,r=t.value;if(Array.isArray(r)){let e=0;for(let n=0;n<r.length;n++){let i=r[n],a=l(i,!0);s(i,t.__data,e),e+=a.storage/Float32Array.BYTES_PER_ELEMENT}}else s(r,t.__data,0);e.bufferSubData(e.UNIFORM_BUFFER,n,t.__data)}}function s(e,t,n){typeof e==`number`||typeof e==`boolean`?t[n]=e:e.isMatrix3?(t[n]=e.elements[0],t[n+1]=e.elements[1],t[n+2]=e.elements[2],t[n+3]=0,t[n+4]=e.elements[3],t[n+5]=e.elements[4],t[n+6]=e.elements[5],t[n+7]=0,t[n+8]=e.elements[6],t[n+9]=e.elements[7],t[n+10]=e.elements[8],t[n+11]=0):ArrayBuffer.isView(e)?t.set(e.subarray(0,t.length-n),n):e.toArray(t,n)}function c(e,t,n){if(t[n]===void 0)return t[n]=typeof e==`number`||typeof e==`boolean`?e:ArrayBuffer.isView(e)?e.slice():e.clone(),!0;{let r=t[n];if(typeof e==`number`||typeof e==`boolean`){if(r!==e)return t[n]=e,!0}else if(ArrayBuffer.isView(e))return!0;else if(r.equals(e)===!1)return r.copy(e),!0}return!1}function l(e,t){let n={boundary:0,storage:0};return typeof e==`number`||typeof e==`boolean`?(n.boundary=4,n.storage=4):e.isVector2?(n.boundary=8,n.storage=8):e.isVector3||e.isColor?(n.boundary=16,n.storage=12):e.isVector4?(n.boundary=16,n.storage=16):e.isMatrix3?(n.boundary=16,n.storage=48):e.isMatrix4?(n.boundary=16,n.storage=64):e.isTexture?li(`WebGLRenderer: Texture samplers can not be part of an uniforms group.`):ArrayBuffer.isView(e)?(n.boundary=16,n.storage=e.byteLength):li(`WebGLRenderer: Unsupported uniform value type.`,e),t===!0&&(n.boundary=16,n.storage=Math.ceil(n.storage/16)*16),n}function u(t){let n=t.target;n.removeEventListener(`dispose`,u),e.deleteBuffer(i[n.id]),delete i[n.id],delete a[n.id]}return{bind:function(e,t){let n=t.program;r.uniformBlockBinding(e,n,i[e.id])},update:function(n,s){let c=i[n.id];c===void 0&&(function(e){let t=e.uniforms,n=0;for(let e=0,r=t.length;e<r;e++){let r=Array.isArray(t[e])?t[e]:[t[e]];for(let i=0,a=r.length;i<a;i++){let a=r[i],o=Array.isArray(a.value)?a.value:[a.value],s=Array.isArray(t[e])||Array.isArray(a.value),c=n;for(let e=0,t=o.length;e<t;e++){let t=l(o[e],s),r=n%16,i=r%t.boundary,a=r+i;n+=i,a!==0&&16-a<t.storage&&(n+=16-a),e===0&&(c=n),n+=t.storage}a.__data=new(a.type===`int`?Int32Array:a.type===`uint`?Uint32Array:Float32Array)((n-c)/Float32Array.BYTES_PER_ELEMENT),a.__offset=c}}let r=n%16;return r>0&&(n+=16-r),e.__size=n,e.__cache={},this}(n),c=function(t){let n=e.createBuffer(),r=t.__size,i=t.usage;return e.bindBuffer(e.UNIFORM_BUFFER,n),e.bufferData(e.UNIFORM_BUFFER,r,i),e.bindBuffer(e.UNIFORM_BUFFER,null),n}(n),i[n.id]=c,n.addEventListener(`dispose`,u));let d=s.program;r.updateUBOMapping(n,d);let f=t.render.frame;a[n.id]!==f&&(function(t){let n=i[t.id],r=t.uniforms,a=t.__cache;e.bindBuffer(e.UNIFORM_BUFFER,n);for(let e=0,t=r.length;e<t;e++){let t=r[e];if(Array.isArray(t))for(let n=0,r=t.length;n<r;n++)o(t[n],e,n,a);else o(t,e,0,a)}e.bindBuffer(e.UNIFORM_BUFFER,null)}(n),a[n.id]=f)},dispose:function(){for(let t in i)e.deleteBuffer(i[t]);i={},a={}}}}var xp=new Uint16Array([12469,15057,12620,14925,13266,14620,13807,14376,14323,13990,14545,13625,14713,13328,14840,12882,14931,12528,14996,12233,15039,11829,15066,11525,15080,11295,15085,10976,15082,10705,15073,10495,13880,14564,13898,14542,13977,14430,14158,14124,14393,13732,14556,13410,14702,12996,14814,12596,14891,12291,14937,11834,14957,11489,14958,11194,14943,10803,14921,10506,14893,10278,14858,9960,14484,14039,14487,14025,14499,13941,14524,13740,14574,13468,14654,13106,14743,12678,14818,12344,14867,11893,14889,11509,14893,11180,14881,10751,14852,10428,14812,10128,14765,9754,14712,9466,14764,13480,14764,13475,14766,13440,14766,13347,14769,13070,14786,12713,14816,12387,14844,11957,14860,11549,14868,11215,14855,10751,14825,10403,14782,10044,14729,9651,14666,9352,14599,9029,14967,12835,14966,12831,14963,12804,14954,12723,14936,12564,14917,12347,14900,11958,14886,11569,14878,11247,14859,10765,14828,10401,14784,10011,14727,9600,14660,9289,14586,8893,14508,8533,15111,12234,15110,12234,15104,12216,15092,12156,15067,12010,15028,11776,14981,11500,14942,11205,14902,10752,14861,10393,14812,9991,14752,9570,14682,9252,14603,8808,14519,8445,14431,8145,15209,11449,15208,11451,15202,11451,15190,11438,15163,11384,15117,11274,15055,10979,14994,10648,14932,10343,14871,9936,14803,9532,14729,9218,14645,8742,14556,8381,14461,8020,14365,7603,15273,10603,15272,10607,15267,10619,15256,10631,15231,10614,15182,10535,15118,10389,15042,10167,14963,9787,14883,9447,14800,9115,14710,8665,14615,8318,14514,7911,14411,7507,14279,7198,15314,9675,15313,9683,15309,9712,15298,9759,15277,9797,15229,9773,15166,9668,15084,9487,14995,9274,14898,8910,14800,8539,14697,8234,14590,7790,14479,7409,14367,7067,14178,6621,15337,8619,15337,8631,15333,8677,15325,8769,15305,8871,15264,8940,15202,8909,15119,8775,15022,8565,14916,8328,14804,8009,14688,7614,14569,7287,14448,6888,14321,6483,14088,6171,15350,7402,15350,7419,15347,7480,15340,7613,15322,7804,15287,7973,15229,8057,15148,8012,15046,7846,14933,7611,14810,7357,14682,7069,14552,6656,14421,6316,14251,5948,14007,5528,15356,5942,15356,5977,15353,6119,15348,6294,15332,6551,15302,6824,15249,7044,15171,7122,15070,7050,14949,6861,14818,6611,14679,6349,14538,6067,14398,5651,14189,5311,13935,4958,15359,4123,15359,4153,15356,4296,15353,4646,15338,5160,15311,5508,15263,5829,15188,6042,15088,6094,14966,6001,14826,5796,14678,5543,14527,5287,14377,4985,14133,4586,13869,4257,15360,1563,15360,1642,15358,2076,15354,2636,15341,3350,15317,4019,15273,4429,15203,4732,15105,4911,14981,4932,14836,4818,14679,4621,14517,4386,14359,4156,14083,3795,13808,3437,15360,122,15360,137,15358,285,15355,636,15344,1274,15322,2177,15281,2765,15215,3223,15120,3451,14995,3569,14846,3567,14681,3466,14511,3305,14344,3121,14037,2800,13753,2467,15360,0,15360,1,15359,21,15355,89,15346,253,15325,479,15287,796,15225,1148,15133,1492,15008,1749,14856,1882,14685,1886,14506,1783,14324,1608,13996,1398,13702,1183]),Sp=null,Cp=class{constructor(e={}){let{canvas:t=ei(),context:n=null,depth:r=!0,stencil:i=!1,alpha:a=!1,antialias:o=!1,premultipliedAlpha:s=!0,preserveDrawingBuffer:c=!1,powerPreference:l=`default`,failIfMajorPerformanceCaveat:u=!1,reversedDepthBuffer:d=!1,outputBufferType:f=no}=e;this.isWebGLRenderer=!0;let p;if(n!==null){if(typeof WebGLRenderingContext<`u`&&n instanceof WebGLRenderingContext)throw Error(`THREE.WebGLRenderer: WebGL 1 is not supported since r163.`);p=n.getContextAttributes().alpha}else p=a;let m=f,h=new Set([L,_r,br]),g=new Set([no,st,it,ye,So,En]),_=new Uint32Array(4),v=new Int32Array(4),y={textures:[],min:[],max:[],resolution:[],intensity:[]},b=null,x=null,S=[],C=[],w=null;this.domElement=t,this.debug={checkShaderErrors:!0,diagnostics:{keywords:!1},onShaderError:null},this.autoClear=!0,this.autoClearColor=!0,this.autoClearDepth=!0,this.autoClearStencil=!0,this.sortObjects=!0,this.clippingPlanes=[],this.localClippingEnabled=!1,this.toneMapping=0,this.toneMappingExposure=1,this.transmissionResolutionScale=1;let T=this,E=!1,D=null,O=null,ee=null,k=null;this._outputColorSpace=we;let A=0,j=0,M=null,N=-1,te=null,ne=new pt,re=new pt,ie=null,ae=new R(0),oe=0,se=t.width,P=t.height,ce=1,F=null,le=null,ue=new pt(0,0,se,P),I=new pt(0,0,se,P),de=!1,fe=new eo,pe=new ts,me=!1,he=!1,ge=new xn,_e=new Ca,ve=new pt,be={background:null,fog:null,environment:null,overrideMaterial:null,isScene:!0},xe=!1;function Se(){return M===null?ce:1}let z=n;function Ce(e,n){return t.getContext(e,n)}let Te,Ee,B,et,V,H,tt,nt,rt,at,ot,ct,lt,ut,dt,ft,mt,ht,gt,_t,vt,yt,bt;try{let e={alpha:!0,depth:r,stencil:i,antialias:o,premultipliedAlpha:s,preserveDrawingBuffer:c,powerPreference:l,failIfMajorPerformanceCaveat:u};if(`setAttribute`in t&&t.setAttribute(`data-engine`,`three.js r188`),t.addEventListener(`webglcontextlost`,Ct,!1),t.addEventListener(`webglcontextrestored`,U,!1),t.addEventListener(`webglcontextcreationerror`,wt,!1),z===null){let t=`webgl2`;if((z=Ce(t,e))===null)throw Ce(t)?Error(`THREE.WebGLRenderer: Error creating WebGL context with your selected attributes.`):Error(`THREE.WebGLRenderer: Error creating WebGL context.`)}xt()}catch(e){throw t.removeEventListener(`webglcontextlost`,Ct,!1),t.removeEventListener(`webglcontextrestored`,U,!1),t.removeEventListener(`webglcontextcreationerror`,wt,!1),ni(`WebGLRenderer: `+e.message),e}function xt(){Te=new il(z),Te.init(),vt=new fp(z,Te),Ee=new yc(z,Te,e,vt),B=new up(z,Te),Ee.reversedDepthBuffer&&d&&B.buffers.depth.setReversed(!0),O=z.createFramebuffer(),ee=z.createFramebuffer(),k=z.createFramebuffer(),et=new sl(z),V=new vf,H=new dp(z,Te,B,V,Ee,vt,et),tt=new rl(T),nt=new tc(z),yt=new _c(z,nt),rt=new al(z,nt,et,yt),at=new ll(z,rt,nt,yt,et),ht=new cl(z,Ee,H),dt=new bc(V),ot=new _f(T,tt,Te,Ee,yt,dt),ct=new yp(T,V),lt=new Sf,ut=new tp(Te),mt=new gc(T,tt,B,at,p,s),ft=new lp(T,at,Ee),bt=new bp(z,et,Ee,B),gt=new vc(z,Te,et),_t=new ol(z,Te,et),et.programs=ot.programs,T.capabilities=Ee,T.extensions=Te,T.properties=V,T.renderLists=lt,T.shadowMap=ft,T.state=B,T.info=et}m!==1009&&(w=new dl(m,t.width,t.height,o,r,i));let St=new gp(T,z);function Ct(e){e.preventDefault(),oi(`WebGLRenderer: Context Lost.`),E=!0}function U(){oi(`WebGLRenderer: Context Restored.`),E=!1;let e=et.autoReset,t=ft.enabled,n=ft.autoUpdate,r=ft.needsUpdate,i=ft.type;xt(),et.autoReset=e,ft.enabled=t,ft.autoUpdate=n,ft.needsUpdate=r,ft.type=i}function wt(e){ni(`WebGLRenderer: A WebGL context could not be created. Reason: `,e.statusMessage)}function Tt(e){let t=e.target;t.removeEventListener(`dispose`,Tt),function(e){(function(e){let t=V.get(e).programs;t!==void 0&&(t.forEach(function(e){ot.releaseProgram(e)}),e.isShaderMaterial||e.isNodeMaterial)&&ot.releaseShaderCache(e)})(e),V.remove(e)}(t)}function Et(e,t,n,r){D!==null&&e.isNodeMaterial&&D.setObject(r,e),me===!0&&dt.setState(e,n,!1),e.transparent===!0&&e.side===2&&e.forceSinglePass===!1?(e.side=1,e.needsUpdate=!0,dn(e,t,r),e.side=0,e.needsUpdate=!0,dn(e,t,r),e.side=2):dn(e,t,r)}this.xr=St,this.getContext=function(){return z},this.getContextAttributes=function(){return z.getContextAttributes()},this.forceContextLoss=function(){let e=Te.get(`WEBGL_lose_context`);e&&e.loseContext()},this.forceContextRestore=function(){let e=Te.get(`WEBGL_lose_context`);e&&e.restoreContext()},this.getPixelRatio=function(){return ce},this.setPixelRatio=function(e){e!==void 0&&e!==ce&&(ce=e,this.setSize(se,P,!1))},this.getSize=function(e){return e.set(se,P)},this.setSize=function(e,n,r=!0){St.isPresenting?li(`WebGLRenderer: Can't change size while VR device is presenting.`):(se=e,P=n,t.width=Math.floor(e*ce),t.height=Math.floor(n*ce),r===!0&&(t.style.width=e+`px`,t.style.height=n+`px`),w!==null&&w.setSize(t.width,t.height),this.setViewport(0,0,e,n))},this.getDrawingBufferSize=function(e){return e.set(se*ce,P*ce).floor()},this.setDrawingBufferSize=function(e,n,r){se=e,P=n,ce=r,t.width=Math.floor(e*r),t.height=Math.floor(n*r),w!==null&&w.setSize(t.width,t.height),this.setViewport(0,0,e,n)},this.setEffects=function(e){if(m===1009)ni(`WebGLRenderer: setEffects() requires outputBufferType set to HalfFloatType or FloatType.`);else{if(e){for(let t=0;t<e.length;t++)if(e[t].isOutputPass===!0){li(`WebGLRenderer: OutputPass is not needed in setEffects(). Tone mapping and color space conversion are applied automatically.`);break}}w.setEffects(e||[])}},this.getCurrentViewport=function(e){return e.copy(ne)},this.getViewport=function(e){return e.copy(ue)},this.setViewport=function(e,t,n,r){e.isVector4?ue.set(e.x,e.y,e.z,e.w):ue.set(e,t,n,r),B.viewport(ne.copy(ue).multiplyScalar(Se()).round())},this.getScissor=function(e){return e.copy(I)},this.setScissor=function(e,t,n,r){e.isVector4?I.set(e.x,e.y,e.z,e.w):I.set(e,t,n,r),B.scissor(re.copy(I).multiplyScalar(Se()).round())},this.getScissorTest=function(){return de},this.setScissorTest=function(e){B.setScissorTest(de=e)},this.setOpaqueSort=function(e){F=e},this.setTransparentSort=function(e){le=e},this.getClearColor=function(e){return e.copy(mt.getClearColor())},this.setClearColor=function(){mt.setClearColor(...arguments)},this.getClearAlpha=function(){return mt.getClearAlpha()},this.setClearAlpha=function(){mt.setClearAlpha(...arguments)},this.clear=function(e=!0,t=!0,n=!0){let r=0;if(e){let e=!1;if(M!==null){let t=M.texture.format;e=h.has(t)}if(e){let e=M.texture.type,t=g.has(e),n=mt.getClearColor(),r=mt.getClearAlpha(),i=n.r,a=n.g,o=n.b;t?(_[0]=i,_[1]=a,_[2]=o,_[3]=r,z.clearBufferuiv(z.COLOR,0,_)):(v[0]=i,v[1]=a,v[2]=o,v[3]=r,z.clearBufferiv(z.COLOR,0,v))}else r|=z.COLOR_BUFFER_BIT}t&&(r|=z.DEPTH_BUFFER_BIT,this.state.buffers.depth.setMask(!0)),n&&(r|=z.STENCIL_BUFFER_BIT,this.state.buffers.stencil.setMask(0xffffffff)),r!==0&&z.clear(r)},this.clearColor=function(){this.clear(!0,!1,!1)},this.clearDepth=function(){this.clear(!1,!0,!1)},this.clearStencil=function(){this.clear(!1,!1,!0)},this.setNodesHandler=function(e){e.setRenderer(this),D=e},this.dispose=function(){t.removeEventListener(`webglcontextlost`,Ct,!1),t.removeEventListener(`webglcontextrestored`,U,!1),t.removeEventListener(`webglcontextcreationerror`,wt,!1),w!==null&&w.dispose(),mt.dispose(),lt.dispose(),ut.dispose(),H.dispose(),V.dispose(),tt.dispose(),at.dispose(),rt.dispose(),yt.dispose(),bt.dispose(),ot.dispose(),St.dispose(),St.removeEventListener(`sessionstart`,tn),St.removeEventListener(`sessionend`,nn),rn.stop()},this.renderBufferDirect=function(e,t,n,r,i,a){t===null&&(t=be);let o=i.isMesh&&i.matrixWorld.determinantAffine()<0,s=function(e,t,n,r,i){t.isScene!==!0&&(t=be),H.resetTextureUnits();let a=t.fog,o=r.isMeshStandardMaterial||r.isMeshLambertMaterial||r.isMeshPhongMaterial?t.environment:null,s=M===null?T.outputColorSpace:M.isXRRenderTarget===!0?M.texture.colorSpace:yo.workingColorSpace,c=r.isMeshStandardMaterial||r.isMeshLambertMaterial&&!r.envMap||r.isMeshPhongMaterial&&!r.envMap,l=tt.get(r.envMap||o,c),u=r.vertexColors===!0&&!!n.attributes.color&&n.attributes.color.itemSize===4,d=!!n.attributes.tangent&&(!!r.normalMap||r.anisotropy>0),f=!!n.morphAttributes.position,p=!!n.morphAttributes.normal,m=!!n.morphAttributes.color,h=0;r.toneMapped&&(M===null||M.isXRRenderTarget===!0)&&(h=T.toneMapping);let g=n.morphAttributes.position||n.morphAttributes.normal||n.morphAttributes.color,_=g===void 0?0:g.length,v=V.get(r),b=x.state.lights;if(me===!0&&(he===!0||e!==te)){let t=e===te&&r.id===N;dt.setState(r,e,t)}let S=!1,C=!1;r.version===v.__version?v.needsLights&&v.lightsStateVersion!==b.state.version||i.isBatchedMesh&&v.batching===!1||!i.isBatchedMesh&&v.batching===!0||i.isBatchedMesh&&v.batchingColor===!0&&i._colorsTexture===null||i.isBatchedMesh&&v.batchingColor===!1&&i._colorsTexture!==null||i.isInstancedMesh&&v.instancing===!1||!i.isInstancedMesh&&v.instancing===!0||i.isSkinnedMesh&&v.skinning===!1||!i.isSkinnedMesh&&v.skinning===!0||i.isInstancedMesh&&v.instancingColor===!0&&i.instanceColor===null||i.isInstancedMesh&&v.instancingColor===!1&&i.instanceColor!==null||i.isInstancedMesh&&v.instancingMorph===!0&&i.morphTexture===null||i.isInstancedMesh&&v.instancingMorph===!1&&i.morphTexture!==null?S=!0:v.envMap===l?r.fog===!0&&v.fog!==a||v.numClippingPlanes!==void 0&&(v.numClippingPlanes!==dt.numPlanes||v.numIntersection!==dt.numIntersection)?S=!0:v.vertexAlphas===u&&v.vertexTangents===d&&v.morphTargets===f&&v.morphNormals===p&&v.morphColors===m&&v.morphTargetsCount===_&&v.numLightProbeGrids===un(x.state.lightProbeGridArray)?(v.outputColorSpace!==s||v.toneMapping!==h)&&(C=!0):S=!0:S=!0:(S=!0,v.__version=r.version);let w=v.currentProgram;(S===!0||C===!0)&&(w=C===!0?function(e,t,n,r,i){let a=V.get(e),o=a.currentProgram.id+`,`+r+`,`+i,s=a.programVariants.get(o);return s===void 0?(s=dn(e,t,n),a.programVariants.set(o,s)):(a.currentProgram=s,a.uniformsList=null,a.outputColorSpace=r,a.toneMapping=i),s}(r,t,i,s,h):dn(r,t,i),D&&r.isNodeMaterial&&D.onUpdateProgram(r,w,v));let E=!1,O=!1,ee=!1,k=w.getUniforms(),A=v.uniforms;if(B.useProgram(w.program)&&(ee=O=E=!0),r.id!==N&&(N=r.id,O=!0),E||te!==e){B.buffers.depth.getReversed()&&e.reversedDepth!==!0&&(e._reversedDepth=!0,e.updateProjectionMatrix()),k.setValue(z,`projectionMatrix`,e.projectionMatrix),k.setValue(z,`viewMatrix`,e.matrixWorldInverse);let t=k.map.cameraPosition;t!==void 0&&t.setValue(z,_e.setFromMatrixPosition(e.matrixWorld)),Ee.logarithmicDepthBuffer&&k.setValue(z,`logDepthBufFC`,2/(Math.log(e.far+1)/Math.LN2)),(r.isMeshPhongMaterial||r.isMeshToonMaterial||r.isMeshLambertMaterial||r.isMeshBasicMaterial||r.isMeshStandardMaterial||r.isShaderMaterial)&&k.setValue(z,`isOrthographic`,e.isOrthographicCamera===!0),te!==e&&(te=e,ee=O=!0)}if(v.needsLights&&(b.state.sunShadowMap.length>0&&k.setValue(z,`sunShadowMap`,b.state.sunShadowMap,H),b.state.directionalShadowMap.length>0&&k.setValue(z,`directionalShadowMap`,b.state.directionalShadowMap,H),b.state.spotShadowMap.length>0&&k.setValue(z,`spotShadowMap`,b.state.spotShadowMap,H),b.state.pointShadowMap.length>0&&k.setValue(z,`pointShadowMap`,b.state.pointShadowMap,H)),i.isSkinnedMesh){k.setOptional(z,i,`bindMatrix`),k.setOptional(z,i,`bindMatrixInverse`);let e=i.skeleton;e&&(e.boneTexture===null&&e.computeBoneTexture(),k.setValue(z,`boneTexture`,e.boneTexture,H))}i.isBatchedMesh&&(k.setOptional(z,i,`batchingTexture`),k.setValue(z,`batchingTexture`,i._matricesTexture,H),k.setOptional(z,i,`batchingIdTexture`),k.setValue(z,`batchingIdTexture`,i._indirectTexture,H),k.setOptional(z,i,`batchingColorTexture`),i._colorsTexture!==null&&k.setValue(z,`batchingColorTexture`,i._colorsTexture,H));let j=n.morphAttributes;if((j.position!==void 0||j.normal!==void 0||j.color!==void 0)&&ht.update(i,n,w),(O||v.receiveShadow!==i.receiveShadow)&&(v.receiveShadow=i.receiveShadow,k.setValue(z,`receiveShadow`,i.receiveShadow)),(r.isMeshStandardMaterial||r.isMeshLambertMaterial||r.isMeshPhongMaterial)&&r.envMap===null&&t.environment!==null&&(A.envMapIntensity.value=t.environmentIntensity),A.dfgLUT!==void 0&&(A.dfgLUT.value=(Sp===null&&(Sp=new wa(xp,16,16,gr,ro),Sp.name=`DFG_LUT`,Sp.minFilter=ca,Sp.magFilter=ca,Sp.wrapS=as,Sp.wrapT=as,Sp.generateMipmaps=!1,Sp.needsUpdate=!0),Sp)),O){if(k.setValue(z,`toneMappingExposure`,T.toneMappingExposure),v.needsLights&&function(e,t){e.ambientLightColor.needsUpdate=t,e.sunLights.needsUpdate=t,e.sunLightShadows.needsUpdate=t,e.directionalLights.needsUpdate=t,e.directionalLightShadows.needsUpdate=t,e.pointLights.needsUpdate=t,e.pointLightShadows.needsUpdate=t,e.spotLights.needsUpdate=t,e.spotLightShadows.needsUpdate=t,e.rectAreaLights.needsUpdate=t,e.hemisphereLights.needsUpdate=t}(A,ee),a&&r.fog===!0&&ct.refreshFogUniforms(A,a),ct.refreshMaterialUniforms(A,r,ce,P,x.state.transmissionRenderTarget[e.id]),v.needsLights&&v.numLightProbeGrids>0){let e=y,t=0;for(let n of x.state.lightProbeGridArray)n.texture!==null&&(e.textures[t]=n.texture,e.min[t]=n.boundingBox.min,e.max[t]=n.boundingBox.max,e.resolution[t]=n.resolution,e.intensity[t]=n.intensity,t++);for(let n in e)e[n].length=t;A.probesSH.value=e.textures,A.probesMin.value=e.min,A.probesMax.value=e.max,A.probesResolution.value=e.resolution,A.probesIntensity.value=e.intensity}vd.upload(z,pn(v),A,H)}if(r.isShaderMaterial&&r.uniformsNeedUpdate===!0&&(vd.upload(z,pn(v),A,H),r.uniformsNeedUpdate=!1),r.isSpriteMaterial&&k.setValue(z,`center`,i.center),k.setValue(z,`modelViewMatrix`,i.modelViewMatrix),k.setValue(z,`normalMatrix`,i.normalMatrix),k.setValue(z,`modelMatrix`,i.matrixWorld),r.uniformsGroups!==void 0){let e=r.uniformsGroups;for(let t=0,n=e.length;t<n;t++){let n=e[t];bt.update(n,w),bt.bind(n,w)}}return w}(e,t,n,r,i);B.setMaterial(r,o);let c=n.index,l=1;if(r.wireframe===!0){if((c=rt.getWireframeAttribute(n))===void 0)return;l=2}let u=n.drawRange,d=n.attributes.position,f=u.start*l,p=(u.start+u.count)*l;a!==null&&(f=Math.max(f,a.start*l),p=Math.min(p,(a.start+a.count)*l)),c===null?d!=null&&(f=Math.max(f,0),p=Math.min(p,d.count)):(f=Math.max(f,0),p=Math.min(p,c.count));let m=p-f;if(m<0||m===1/0)return;yt.setup(i,r,s,n,c);let h,g=gt;if(c!==null&&(h=nt.get(c),(g=_t).setIndex(h)),i.isMesh)r.wireframe===!0?(B.setLineWidth(r.wireframeLinewidth*Se()),g.setMode(z.LINES)):g.setMode(z.TRIANGLES);else if(i.isLine){let e=r.linewidth;e===void 0&&(e=1),B.setLineWidth(e*Se()),i.isLineSegments?g.setMode(z.LINES):i.isLineLoop?g.setMode(z.LINE_LOOP):g.setMode(z.LINE_STRIP)}else i.isPoints?g.setMode(z.POINTS):i.isSprite&&g.setMode(z.TRIANGLES);if(i.isBatchedMesh){if(Te.get(`WEBGL_multi_draw`))g.renderMultiDraw(i._multiDrawStarts,i._multiDrawCounts,i._multiDrawCount);else{let e=i._multiDrawStarts,t=i._multiDrawCounts,n=i._multiDrawCount,a=c?nt.get(c).bytesPerElement:1,o=V.get(r).currentProgram.getUniforms();for(let r=0;r<n;r++)o.setValue(z,`_gl_DrawID`,r),g.render(e[r]/a,t[r])}}else if(i.isInstancedMesh)g.renderInstances(f,m,i.count);else if(n.isInstancedBufferGeometry){let e=n._maxInstanceCount===void 0?1/0:n._maxInstanceCount,t=Math.min(n.instanceCount,e);g.renderInstances(f,m,t)}else g.render(f,m)},this.compile=function(e,t,n=null){n===null&&(n=e),D!==null&&D.renderStart(e,t,n),x=ut.get(n),x.init(t),C.push(x),n.traverseVisible(function(e){e.isLight&&e.layers.test(t.layers)&&(x.pushLight(e),e.castShadow&&x.pushShadow(e))}),e!==n&&e.traverseVisible(function(e){e.isLight&&e.layers.test(t.layers)&&(x.pushLight(e),e.castShadow&&x.pushShadow(e))}),x.setupLights(),D!==null&&D.updateLights(x.state.lightsArray),he=this.localClippingEnabled,(me=dt.init(this.clippingPlanes,he))===!0&&dt.setGlobalState(this.clippingPlanes,t),D!==null&&ft.render(x.state.shadowsArray,n,t);let r=new Set;return e.traverse(function(e){if(!(e.isMesh||e.isPoints||e.isLine||e.isSprite))return;let i=e.material;if(i){if(Array.isArray(i))for(let a=0;a<i.length;a++){let o=i[a];Et(o,n,t,e),r.add(o)}else Et(i,n,t,e),r.add(i)}}),x=C.pop(),D!==null&&D.renderEnd(),r},this.compileAsync=function(e,t,n=null){let r=this.compile(e,t,n);return new Promise(t=>{function n(){r.forEach(function(e){let t=V.get(e).currentProgram;(t===void 0||t.isReady())&&r.delete(e)}),r.size===0?t(e):setTimeout(n,10)}Te.get(`KHR_parallel_shader_compile`)===null?setTimeout(n,10):n()})};let en=null;function tn(){rn.stop()}function nn(){rn.start()}let rn=new ec;function an(e,t,n,r){if(e.visible===!1)return;if(e.layers.test(t.layers)){if(e.isGroup)n=e.renderOrder;else if(e.isLOD)e.autoUpdate===!0&&e.update(t);else if(e.isLight)x.pushLight(e),e.castShadow&&x.pushShadow(e);else if(e.isSprite){let i=t.isArrayCamera?pe:fe;if(!e.frustumCulled||e.intersectsFrustum(i)){r&&ve.setFromMatrixPosition(e.matrixWorld).applyMatrix4(ge);let i=at.update(e),a=e.material;a.visible&&b.push(e,i,a,n,ve.z,null,t)}}else if(e.isMesh||e.isLine||e.isPoints){let i=t.isArrayCamera?pe:fe;if(!e.frustumCulled||e.intersectsFrustum(i)){let i=at.update(e),a=e.material;if(r&&(e.boundingSphere===void 0?(i.boundingSphere===null&&i.computeBoundingSphere(),ve.copy(i.boundingSphere.center)):(e.boundingSphere===null&&e.computeBoundingSphere(),ve.copy(e.boundingSphere.center)),ve.applyMatrix4(e.matrixWorld).applyMatrix4(ge)),Array.isArray(a)){let r=i.groups;for(let o=0,s=r.length;o<s;o++){let s=r[o],c=a[s.materialIndex];c&&c.visible&&b.push(e,i,c,n,ve.z,s,t)}}else a.visible&&b.push(e,i,a,n,ve.z,null,t)}}}let i=e.children;for(let e=0,a=i.length;e<a;e++)an(i[e],t,n,r)}function on(e,t,n,r){let{opaque:i,transmissive:a,transparent:o}=e;x.setupLightsView(n),me===!0&&dt.setGlobalState(T.clippingPlanes,n),r&&B.viewport(ne.copy(r)),i.length>0&&cn(i,t,n),a.length>0&&cn(a,t,n),o.length>0&&cn(o,t,n),B.buffers.depth.setTest(!0),B.buffers.depth.setMask(!0),B.buffers.color.setMask(!0),B.setPolygonOffset(!1)}function sn(e,t,n,r){if((n.isScene===!0?n.overrideMaterial:null)!==null)return;if(x.state.transmissionRenderTarget[r.id]===void 0){let e=Te.has(`EXT_color_buffer_half_float`)||Te.has(`EXT_color_buffer_float`);x.state.transmissionRenderTarget[r.id]=new cr(1,1,{generateMipmaps:!0,type:e?ro:no,minFilter:lo,samples:Math.max(4,Ee.samples),stencilBuffer:i,resolveDepthBuffer:!1,resolveStencilBuffer:!1,storeMultisampledDepthBuffer:!1,storeMultisampledStencilBuffer:!1,colorSpace:yo.workingColorSpace})}let a=x.state.transmissionRenderTarget[r.id],o=r.viewport||ne;a.setSize(o.z*T.transmissionResolutionScale,o.w*T.transmissionResolutionScale);let s=T.getRenderTarget(),c=T.getActiveCubeFace(),l=T.getActiveMipmapLevel();T.setRenderTarget(a),T.getClearColor(ae),(oe=T.getClearAlpha())<1&&T.setClearColor(0xffffff,.5),T.clear(),xe&&mt.render(n);let u=T.toneMapping;T.toneMapping=0;let d=r.viewport;if(r.viewport!==void 0&&(r.viewport=void 0),x.setupLightsView(r),me===!0&&dt.setGlobalState(T.clippingPlanes,r),cn(e,n,r),H.updateMultisampleRenderTarget(a),H.updateRenderTargetMipmap(a),Te.has(`WEBGL_multisampled_render_to_texture`)===!1){let e=!1;for(let i=0,a=t.length;i<a;i++){let{object:a,geometry:o,material:s,group:c}=t[i];if(s.side===2&&a.layers.test(r.layers)){let t=s.side;s.side=1,s.needsUpdate=!0,ln(a,n,r,o,s,c),s.side=t,s.needsUpdate=!0,e=!0}}e===!0&&(H.updateMultisampleRenderTarget(a),H.updateRenderTargetMipmap(a))}T.setRenderTarget(s,c,l),T.setClearColor(ae,oe),d!==void 0&&(r.viewport=d),T.toneMapping=u}function cn(e,t,n){let r=t.isScene===!0?t.overrideMaterial:null;for(let i=0,a=e.length;i<a;i++){let a=e[i],{object:o,geometry:s,group:c}=a,l=a.material;l.allowOverride===!0&&r!==null&&(l=r),o.layers.test(n.layers)&&ln(o,t,n,s,l,c)}}function ln(e,t,n,r,i,a){D!==null&&i.isNodeMaterial&&D.setObject(e,i),e.onBeforeRender(T,t,n,r,i,a),e.modelViewMatrix.multiplyMatrices(n.matrixWorldInverse,e.matrixWorld),e.normalMatrix.getNormalMatrix(e.modelViewMatrix),i.onBeforeRender(T,t,n,r,e,a),i.transparent===!0&&i.side===2&&i.forceSinglePass===!1?(i.side=1,i.needsUpdate=!0,T.renderBufferDirect(n,t,r,i,e,a),i.side=0,i.needsUpdate=!0,T.renderBufferDirect(n,t,r,i,e,a),i.side=2):T.renderBufferDirect(n,t,r,i,e,a),e.onAfterRender(T,t,n,r,i,a)}function un(e){let t=0;for(let n of e)n.texture!==null&&t++;return t}function dn(e,t,n){t.isScene!==!0&&(t=be);let r=V.get(e),i=x.state.lights,a=x.state.shadowsArray,o=i.state.version,s=ot.getParameters(e,i.state,a,t,n,x.state.lightProbeGridArray),c=ot.getProgramCacheKey(s),l=r.programs;r.environment=e.isMeshStandardMaterial||e.isMeshLambertMaterial||e.isMeshPhongMaterial?t.environment:null,r.fog=t.fog;let u=e.isMeshStandardMaterial||e.isMeshLambertMaterial&&!e.envMap||e.isMeshPhongMaterial&&!e.envMap;r.envMap=tt.get(e.envMap||r.environment,u),r.envMapRotation=r.environment!==null&&e.envMap===null?t.environmentRotation:e.envMapRotation,l===void 0&&(e.addEventListener(`dispose`,Tt),l=new Map,r.programs=l,r.programVariants=new Map);let d=l.get(c);if(d!==void 0){if(r.currentProgram===d&&r.lightsStateVersion===o)return mn(e,s),d}else s.uniforms=ot.getUniforms(e),D!==null&&e.isNodeMaterial&&D.build(e,n,s),e.onBeforeCompile(s,T),d=ot.acquireProgram(s,c),l.set(c,d),r.uniforms=s.uniforms;let f=r.uniforms;return(!e.isShaderMaterial&&!e.isRawShaderMaterial||e.clipping===!0)&&(f.clippingPlanes=dt.uniform),mn(e,s),r.needsLights=e.isMeshLambertMaterial||e.isMeshToonMaterial||e.isMeshPhongMaterial||e.isMeshStandardMaterial||e.isShadowMaterial||e.isShaderMaterial&&e.lights===!0,r.lightsStateVersion=o,r.needsLights&&(f.ambientLightColor.value=i.state.ambient,f.sunLights.value=i.state.sun,f.sunLightShadows.value=i.state.sunShadow,f.directionalLights.value=i.state.directional,f.directionalLightShadows.value=i.state.directionalShadow,f.spotLights.value=i.state.spot,f.spotLightShadows.value=i.state.spotShadow,f.rectAreaLights.value=i.state.rectArea,f.ltc_1.value=i.state.rectAreaLTC1,f.ltc_2.value=i.state.rectAreaLTC2,f.pointLights.value=i.state.point,f.pointLightShadows.value=i.state.pointShadow,f.hemisphereLights.value=i.state.hemi,f.sunShadowMatrix.value=i.state.sunShadowMatrix,f.sunShadowCascade.value=i.state.sunShadowCascade,f.directionalShadowMatrix.value=i.state.directionalShadowMatrix,f.spotLightMatrix.value=i.state.spotLightMatrix,f.spotLightMap.value=i.state.spotLightMap,f.pointShadowMatrix.value=i.state.pointShadowMatrix),r.numLightProbeGrids=un(x.state.lightProbeGridArray),r.currentProgram=d,r.uniformsList=null,d}function pn(e){if(e.uniformsList===null){let t=e.currentProgram.getUniforms();e.uniformsList=vd.seqWithValue(t.seq,e.uniforms)}return e.uniformsList}function mn(e,t){let n=V.get(e);n.outputColorSpace=t.outputColorSpace,n.batching=t.batching,n.batchingColor=t.batchingColor,n.instancing=t.instancing,n.instancingColor=t.instancingColor,n.instancingMorph=t.instancingMorph,n.skinning=t.skinning,n.morphTargets=t.morphTargets,n.morphNormals=t.morphNormals,n.morphColors=t.morphColors,n.morphTargetsCount=t.morphTargetsCount,n.numClippingPlanes=t.numClippingPlanes,n.numIntersection=t.numClipIntersection,n.vertexAlphas=t.vertexAlphas,n.vertexTangents=t.vertexTangents,n.toneMapping=t.toneMapping}function hn(e){let t=V.get(e);return(t.__readFormat!==e.format||t.__readType!==e.type)&&(t.__readFormat=e.format,t.__readType=e.type,t.__formatReadable=Ee.textureFormatReadable(e.format),t.__typeReadable=Ee.textureTypeReadable(e.type)),t}rn.setAnimationLoop(function(e){en&&en(e)}),typeof self<`u`&&rn.setContext(self),this.setAnimationLoop=function(e){en=e,St.setAnimationLoop(e),e===null?rn.stop():rn.start()},St.addEventListener(`sessionstart`,tn),St.addEventListener(`sessionend`,nn),this.render=function(e,t){if(t!==void 0&&t.isCamera!==!0){ni(`WebGLRenderer.render: camera is not an instance of THREE.Camera.`);return}if(E===!0)return;D!==null&&D.renderStart(e,t);let n=St.enabled===!0&&St.isPresenting===!0,r=w!==null&&(M===null||n)&&w.begin(T,M);if(e.matrixWorldAutoUpdate===!0&&e.updateMatrixWorld(),t.parent===null&&t.matrixWorldAutoUpdate===!0&&t.updateMatrixWorld(),St.enabled===!0&&St.isPresenting===!0&&(w===null||w.isCompositing()===!1)&&(St.cameraAutoUpdate===!0&&St.updateCamera(t),t=St.getCamera()),e.isScene===!0&&e.onBeforeRender(T,e,t,M),x=ut.get(e,C.length),x.init(t),x.state.textureUnits=H.getTextureUnits(),C.push(x),ge.multiplyMatrices(t.projectionMatrix,t.matrixWorldInverse),t.isArrayCamera?pe.setFromArrayCamera(t):fe.setFromProjectionMatrix(ge,nr,t.reversedDepth),he=this.localClippingEnabled,me=dt.init(this.clippingPlanes,he),b=lt.get(e,S.length),b.init(),S.push(b),this.info.render.frame++,St.enabled===!0&&St.isPresenting===!0){let e=T.xr.getDepthSensingMesh();e!==null&&an(e,t,-1/0,T.sortObjects)}an(e,t,0,T.sortObjects),b.finish(),D!==null&&D.updateLights(x.state.lightsArray),T.sortObjects===!0&&b.sort(F,le),(xe=St.enabled===!1||St.isPresenting===!1||St.hasDepthSensing()===!1)&&mt.addToRenderList(b,e),this.info.autoReset===!0&&this.info.reset(),me===!0&&dt.beginShadows();let i=x.state.shadowsArray;if(ft.render(i,e,t),me===!0&&dt.endShadows(),(r&&w.hasRenderPass())===!1){let n=b.opaque,r=b.transmissive;if(x.setupLights(),t.isArrayCamera){let i=t.cameras;if(r.length>0)for(let t=0,a=i.length;t<a;t++)sn(n,r,e,i[t]);xe&&mt.render(e);for(let t=0,n=i.length;t<n;t++){let n=i[t];on(b,e,n,n.viewport)}}else r.length>0&&sn(n,r,e,t),xe&&mt.render(e),on(b,e,t)}M!==null&&j===0&&(H.updateMultisampleRenderTarget(M),H.updateRenderTargetMipmap(M)),r&&w.end(T),e.isScene===!0&&e.onAfterRender(T,e,t),yt.resetDefaultState(),N=-1,te=null,C.pop(),C.length>0?(x=C[C.length-1],H.setTextureUnits(x.state.textureUnits),me===!0&&dt.setGlobalState(T.clippingPlanes,x.state.camera)):x=null,S.pop(),b=S.length>0?S[S.length-1]:null,D!==null&&D.renderEnd()},this.getActiveCubeFace=function(){return A},this.getActiveMipmapLevel=function(){return j},this.getRenderTarget=function(){return M},this.setRenderTargetTextures=function(e,t,n){let r=V.get(e);r.__autoAllocateDepthBuffer=e.resolveDepthBuffer===!1,r.__autoAllocateDepthBuffer===!1&&(r.__useRenderToTexture=!1),V.get(e.texture).__webglTexture=t,V.get(e.depthTexture).__webglTexture=r.__autoAllocateDepthBuffer?void 0:n,r.__hasExternalTextures=!0},this.setRenderTargetFramebuffer=function(e,t){let n=V.get(e);n.__webglFramebuffer=t,n.__useDefaultFramebuffer=t===void 0},this.setRenderTarget=function(e,t=0,n=0){M=e,A=t,j=n;let r=null,i=!1,a=!1;if(e){let o=V.get(e);if(o.__useDefaultFramebuffer!==void 0){B.bindFramebuffer(z.FRAMEBUFFER,o.__webglFramebuffer),ne.copy(e.viewport),re.copy(e.scissor),ie=e.scissorTest,B.viewport(ne),B.scissor(re),B.setScissorTest(ie),N=-1;return}if(o.__webglFramebuffer===void 0)H.setupRenderTarget(e);else if(o.__hasExternalTextures)H.rebindTextures(e,V.get(e.texture).__webglTexture,V.get(e.depthTexture).__webglTexture);else if(e.depthBuffer){let t=e.depthTexture;if(o.__boundDepthTexture!==t){if(t!==null&&V.has(t)&&(e.width!==t.image.width||e.height!==t.image.height))throw Error(`THREE.WebGLRenderer: Attached DepthTexture is initialized to the incorrect size.`);H.setupDepthRenderbuffer(e)}}let s=e.texture;(s.isData3DTexture||s.isDataArrayTexture||s.isCompressedArrayTexture)&&(a=!0);let c=V.get(e).__webglFramebuffer;e.isWebGLCubeRenderTarget?(r=Array.isArray(c[t])?c[t][n]:c[t],i=!0):r=e.samples>0&&H.useMultisampledRTT(e)===!1?V.get(e).__webglMultisampledFramebuffer:Array.isArray(c)?c[n]:c,ne.copy(e.viewport),re.copy(e.scissor),ie=e.scissorTest}else ne.copy(ue).multiplyScalar(ce).round(),re.copy(I).multiplyScalar(ce).round(),ie=de;if(n!==0&&(r=O),B.bindFramebuffer(z.FRAMEBUFFER,r)&&B.drawBuffers(e,r),B.viewport(ne),B.scissor(re),B.setScissorTest(ie),i){let r=V.get(e.texture);z.framebufferTexture2D(z.FRAMEBUFFER,z.COLOR_ATTACHMENT0,z.TEXTURE_CUBE_MAP_POSITIVE_X+t,r.__webglTexture,n)}else if(a)for(let r=0;r<e.textures.length;r++){let i=V.get(e.textures[r]);z.framebufferTextureLayer(z.FRAMEBUFFER,z.COLOR_ATTACHMENT0+r,i.__webglTexture,n,t)}else if(e!==null&&n!==0){let t=V.get(e.texture);z.framebufferTexture2D(z.FRAMEBUFFER,z.COLOR_ATTACHMENT0,z.TEXTURE_2D,t.__webglTexture,n)}N=-1},this.readRenderTargetPixels=function(e,t,n,r,i,a,o,s=0){if(!(e&&e.isWebGLRenderTarget)){ni(`WebGLRenderer.readRenderTargetPixels: renderTarget is not THREE.WebGLRenderTarget.`);return}let c=V.get(e).__webglFramebuffer;if(e.isWebGLCubeRenderTarget&&o!==void 0&&(c=c[o]),Array.isArray(c)&&(c=c[0]),c){let o=B.getBoundFramebuffer(z.READ_FRAMEBUFFER);B.bindFramebuffer(z.READ_FRAMEBUFFER,c);try{let o=e.textures[s],c=o.format,l=o.type;e.textures.length>1&&z.readBuffer(z.COLOR_ATTACHMENT0+s);let u=hn(o);if(u.__formatReadable===!1){ni(`WebGLRenderer.readRenderTargetPixels: renderTarget is not in RGBA or implementation defined format.`);return}if(u.__typeReadable===!1){ni(`WebGLRenderer.readRenderTargetPixels: renderTarget is not in UnsignedByteType or implementation defined type.`);return}t>=0&&t<=e.width-r&&n>=0&&n<=e.height-i&&z.readPixels(t,n,r,i,vt.convert(c),vt.convert(l),a)}finally{B.bindFramebuffer(z.READ_FRAMEBUFFER,o)}}},this.readRenderTargetPixelsAsync=async function(e,t,n,r,i,a,o,s=0){if(!(e&&e.isWebGLRenderTarget))throw Error(`THREE.WebGLRenderer.readRenderTargetPixels: renderTarget is not THREE.WebGLRenderTarget.`);let c=V.get(e).__webglFramebuffer;if(e.isWebGLCubeRenderTarget&&o!==void 0&&(c=c[o]),Array.isArray(c)&&(c=c[0]),c){if(t>=0&&t<=e.width-r&&n>=0&&n<=e.height-i){let o=B.getBoundFramebuffer(z.READ_FRAMEBUFFER);B.bindFramebuffer(z.READ_FRAMEBUFFER,c);let l=e.textures[s],u=l.format,d=l.type;e.textures.length>1&&z.readBuffer(z.COLOR_ATTACHMENT0+s);let f=hn(l);if(f.__formatReadable===!1)throw Error(`THREE.WebGLRenderer.readRenderTargetPixelsAsync: renderTarget is not in RGBA or implementation defined format.`);if(f.__typeReadable===!1)throw Error(`THREE.WebGLRenderer.readRenderTargetPixelsAsync: renderTarget is not in UnsignedByteType or implementation defined type.`);let p=z.createBuffer();z.bindBuffer(z.PIXEL_PACK_BUFFER,p),z.bufferData(z.PIXEL_PACK_BUFFER,a.byteLength,z.STREAM_READ),z.readPixels(t,n,r,i,vt.convert(u),vt.convert(d),0),z.bindBuffer(z.PIXEL_PACK_BUFFER,null),B.bindFramebuffer(z.READ_FRAMEBUFFER,o);let m=z.fenceSync(z.SYNC_GPU_COMMANDS_COMPLETE,0);return z.flush(),await ci(z,m,4),z.bindBuffer(z.PIXEL_PACK_BUFFER,p),z.getBufferSubData(z.PIXEL_PACK_BUFFER,0,a),z.bindBuffer(z.PIXEL_PACK_BUFFER,null),z.deleteBuffer(p),z.deleteSync(m),a}throw Error(`THREE.WebGLRenderer.readRenderTargetPixelsAsync: requested read bounds are out of range.`)}},this.copyFramebufferToTexture=function(e,t=null,n=0){let r=2**-n,i=Math.floor(e.image.width*r),a=Math.floor(e.image.height*r),o=t===null?0:t.x,s=t===null?0:t.y;H.setTexture2D(e,0),B.activeTexture(z.TEXTURE0),z.copyTexSubImage2D(z.TEXTURE_2D,n,0,0,o,s,i,a),B.unbindTexture()},this.copyTextureToTexture=function(e,t,n=null,r=null,i=0,a=0){let o,s,c,l,u,d,f,p,m,h=e.isCompressedTexture?e.mipmaps[a]:e.image;if(n!==null)o=n.max.x-n.min.x,s=n.max.y-n.min.y,c=n.isBox3?n.max.z-n.min.z:1,l=n.min.x,u=n.min.y,d=n.isBox3?n.min.z:0;else{let t=2**-i;o=Math.floor(e.width*t),s=Math.floor(e.height*t),c=e.isDataArrayTexture?h.depth:e.isData3DTexture?Math.floor(h.depth*t):1,d=u=l=0}r===null?m=p=f=0:(f=r.x,p=r.y,m=r.z);let g=vt.convert(t.format),_=vt.convert(t.type),v;t.isData3DTexture?(H.setTexture3D(t,0),v=z.TEXTURE_3D):t.isDataArrayTexture||t.isCompressedArrayTexture?(H.setTexture2DArray(t,0),v=z.TEXTURE_2D_ARRAY):(H.setTexture2D(t,0),v=z.TEXTURE_2D),B.activeTexture(z.TEXTURE0),B.pixelStorei(z.UNPACK_FLIP_Y_WEBGL,t.flipY),B.pixelStorei(z.UNPACK_PREMULTIPLY_ALPHA_WEBGL,t.premultiplyAlpha),B.pixelStorei(z.UNPACK_ALIGNMENT,t.unpackAlignment);let y=B.getParameter(z.UNPACK_ROW_LENGTH),b=B.getParameter(z.UNPACK_IMAGE_HEIGHT),x=B.getParameter(z.UNPACK_SKIP_PIXELS),S=B.getParameter(z.UNPACK_SKIP_ROWS),C=B.getParameter(z.UNPACK_SKIP_IMAGES);B.pixelStorei(z.UNPACK_ROW_LENGTH,h.width),B.pixelStorei(z.UNPACK_IMAGE_HEIGHT,h.height),B.pixelStorei(z.UNPACK_SKIP_PIXELS,l),B.pixelStorei(z.UNPACK_SKIP_ROWS,u),B.pixelStorei(z.UNPACK_SKIP_IMAGES,d);let w=e.isDataArrayTexture||e.isData3DTexture,T=t.isDataArrayTexture||t.isData3DTexture;if(e.isDepthTexture){let n=V.get(e),r=V.get(t),h=V.get(n.__renderTarget),g=V.get(r.__renderTarget);B.bindFramebuffer(z.READ_FRAMEBUFFER,h.__webglFramebuffer),B.bindFramebuffer(z.DRAW_FRAMEBUFFER,g.__webglFramebuffer);for(let n=0;n<c;n++)w&&(z.framebufferTextureLayer(z.READ_FRAMEBUFFER,z.COLOR_ATTACHMENT0,V.get(e).__webglTexture,i,d+n),z.framebufferTextureLayer(z.DRAW_FRAMEBUFFER,z.COLOR_ATTACHMENT0,V.get(t).__webglTexture,a,m+n)),z.blitFramebuffer(l,u,l+o,u+s,f,p,f+o,p+s,z.DEPTH_BUFFER_BIT,z.NEAREST);B.bindFramebuffer(z.READ_FRAMEBUFFER,null),B.bindFramebuffer(z.DRAW_FRAMEBUFFER,null)}else if(i!==0||e.isRenderTargetTexture||V.has(e)){let n=V.get(e),r=V.get(t);B.bindFramebuffer(z.READ_FRAMEBUFFER,ee),B.bindFramebuffer(z.DRAW_FRAMEBUFFER,k);for(let e=0;e<c;e++)w?z.framebufferTextureLayer(z.READ_FRAMEBUFFER,z.COLOR_ATTACHMENT0,n.__webglTexture,i,d+e):z.framebufferTexture2D(z.READ_FRAMEBUFFER,z.COLOR_ATTACHMENT0,z.TEXTURE_2D,n.__webglTexture,i),T?z.framebufferTextureLayer(z.DRAW_FRAMEBUFFER,z.COLOR_ATTACHMENT0,r.__webglTexture,a,m+e):z.framebufferTexture2D(z.DRAW_FRAMEBUFFER,z.COLOR_ATTACHMENT0,z.TEXTURE_2D,r.__webglTexture,a),i===0?T?z.copyTexSubImage3D(v,a,f,p,m+e,l,u,o,s):z.copyTexSubImage2D(v,a,f,p,l,u,o,s):z.blitFramebuffer(l,u,l+o,u+s,f,p,f+o,p+s,z.COLOR_BUFFER_BIT,z.NEAREST);B.bindFramebuffer(z.READ_FRAMEBUFFER,null),B.bindFramebuffer(z.DRAW_FRAMEBUFFER,null)}else T?e.isDataTexture||e.isData3DTexture?z.texSubImage3D(v,a,f,p,m,o,s,c,g,_,h.data):t.isCompressedArrayTexture?z.compressedTexSubImage3D(v,a,f,p,m,h.width,h.height,c,g,h.data):z.texSubImage3D(v,a,f,p,m,o,s,c,g,_,h):e.isDataTexture?z.texSubImage2D(z.TEXTURE_2D,a,f,p,o,s,g,_,h.data):e.isCompressedTexture?z.compressedTexSubImage2D(z.TEXTURE_2D,a,f,p,h.width,h.height,g,h.data):z.texSubImage2D(z.TEXTURE_2D,a,f,p,o,s,g,_,h);B.pixelStorei(z.UNPACK_ROW_LENGTH,y),B.pixelStorei(z.UNPACK_IMAGE_HEIGHT,b),B.pixelStorei(z.UNPACK_SKIP_PIXELS,x),B.pixelStorei(z.UNPACK_SKIP_ROWS,S),B.pixelStorei(z.UNPACK_SKIP_IMAGES,C),a===0&&t.generateMipmaps===!0&&t.mipmapsAutoUpdate===!0&&z.generateMipmap(v),B.unbindTexture()},this.initRenderTarget=function(e){V.get(e).__webglFramebuffer===void 0&&H.setupRenderTarget(e)},this.initTexture=function(e){e.isCubeTexture?H.setTextureCube(e,0):e.isData3DTexture?H.setTexture3D(e,0):e.isDataArrayTexture||e.isCompressedArrayTexture?H.setTexture2DArray(e,0):H.setTexture2D(e,0),B.unbindTexture()},this.resetState=function(){A=0,j=0,M=null,B.reset(),yt.reset()},typeof __THREE_DEVTOOLS__<`u`&&__THREE_DEVTOOLS__.dispatchEvent(new CustomEvent(`observe`,{detail:this}))}get coordinateSystem(){return nr}get outputColorSpace(){return this._outputColorSpace}set outputColorSpace(e){this._outputColorSpace=e;let t=this.getContext();t.drawingBufferColorSpace=yo._getDrawingBufferColorSpace(e),t.unpackColorSpace=yo._getUnpackColorSpace()}},wp=[`P1A`,`P1B`,`P1C`,`P2`,`P3`,`P4`,`P5`],Tp={P1:{name:`East Coast`,at:q(-79.2,37.4)},P1A:{name:`New England`,at:q(-69.9,44.9),aside:mn(-73.9,48.9)},P1B:{name:`Central Atlantic`,at:q(-77.2,41.8),aside:mn(-80.6,46.1)},P1C:{name:`Lower Atlantic`,at:q(-81.6,33.9)},P2:{name:`Midwest`,at:q(-93.4,42.6)},P3:{name:`Gulf Coast`,at:q(-98.6,31.6)},P4:{name:`Rocky Mountain`,at:q(-108.9,43.6)},P5:{name:`West Coast`,at:q(-118.2,40.9)}},Ep=e=>`PADD ${e.slice(1)}`,em=(e,t)=>e.startsWith(t),tm=e=>wp.filter(t=>em(t,e)),nm=e=>e in Tp,rm={};for(let e of[`CT`,`ME`,`MA`,`NH`,`RI`,`VT`])rm[e]=`P1A`;for(let e of[`DE`,`DC`,`MD`,`NJ`,`NY`,`PA`])rm[e]=`P1B`;for(let e of[`FL`,`GA`,`NC`,`SC`,`VA`,`WV`])rm[e]=`P1C`;var im=class{changed;values={product:`DISTILLATE`,region:`US`,refineries:null,basins:null,gauges:null,runs:null,network:null,measure:null,playback:null,scenario:null,storms:null,events:null,weather:null,alerts:null,hubs:null,routes:null,areas:null,selected:null,pointed:null};listeners=new Map;constructor(e=()=>{}){this.changed=e}get(e){return this.values[e]}set(e){let t=Object.keys(e).filter(t=>e[t]!==void 0&&e[t]!==this.values[t]);if(t.length){Object.assign(this.values,Object.fromEntries(t.map(t=>[t,e[t]])));for(let e of t)this.listeners.get(e)?.forEach(t=>t(this.values[e]));this.changed()}}on(e,t){let n=this.listeners.get(e)??new Set;return this.listeners.set(e,n),n.add(t),t(this.values[e]),()=>n.delete(t)}};function am(e){return e===`REPORTED`||e===`DERIVED`?`observed`:`estimated`}var om=`#f7f2e6`,sm=`#d4605a`,cm=`#3fa9b8`,lm=`#87625f`,um=`#4f737a`,dm=`#a9c1d2`,fm=e=>e.lon!==null&&e.lat!==null||e.region!==null&&nm(e.region),pm=34,mm=e=>e.length<=pm?e:`${e.slice(0,e.lastIndexOf(` `,33)).replace(/[,;:]$/,``)}…`,hm=e=>e===`US`?`United States`:nm(e)?`${Tp[e].name} (${Ep(e)})`:e;function gm(e){let t=({at:e})=>Array.isArray(e)?e.map(e=>Math.round(e/12)).join():`${e.region} ${e.side}`,n=new Map,r=new Map;for(let r of e)n.set(t(r),(n.get(t(r))??0)+1);return e.map(e=>{let i=t(e),a=r.get(i)??0;return r.set(i,a+1),{...e,seat:[a,n.get(i)]}})}function _m({title:e,kind:t,when:n}){let[r,i]=t===`refinery`?e.split(`: `):[e];return i?{text:mm(r),detail:mm(S(i))}:{text:mm(e),detail:n}}function vm({events:e}){return gm(e.filter(fm).map((e,t)=>{let{text:n,detail:r}=_m(e),i=e.category===`hurricane`,a=e.lon!==null&&e.lat!==null;return{id:e.id,at:a?q(e.lon,e.lat):{region:e.region,side:`below`},shape:i?`storm`:`diamond`,size:i?25:13,fill:om,label:{text:n,detail:e.state===`ahead`&&!/^(Expected|Warnings)/.test(r)?`Expected`:r,priority:(a?W.value+60:W.region-20)-t},card:function(e){let t=[{name:`When`,value:e.when}],[n,...r]=e.regions;return n&&n!==`US`&&t.push({name:`Where`,value:hm(n)}),r.length&&t.push({name:`Also felt in`,value:r.map(e=>e===`US`?`the whole country`:nm(e)?Tp[e].name:e).join(`, `)}),e.product_names.length&&t.push({name:`Products`,value:e.product_names.join(`, `)}),e.fact&&t.push({name:`Latest report, ${p(e.fact.date)}`,value:e.fact.text}),{title:e.title,subtitle:[e.category_name,e.place].filter(Boolean).join(`, `),evidence:`observed`,rows:t,note:e.note??e.place_note??void 0,period:e.fact?p(e.fact.date):void 0,source:e.fact?.source,link:e.fact?{name:`Read the source`,url:e.fact.url}:void 0}}(e),name:e.title,extent:e.when,weight:1e3-t}}))}var ym=(e,t)=>`${h(e,``,0)} ${t}${e===1?``:`s`}`,bm=e=>e?x(e):null;function xm(e,{source:t,note:n,retrieved_at:r}){let i=e.kinds.map(e=>({name:e.name,value:ym(e.count,`alert`)}));return e.starts_at&&i.push({name:`First one starts`,value:bm(e.starts_at)}),e.ends_at&&i.push({name:`Last one ends`,value:bm(e.ends_at)}),{title:e.name,subtitle:e.state_name,evidence:`observed`,rows:i,note:`${e.is_outlined?`The sign stands in the middle of the areas.`:`These alerts name zones and no outline, so the sign stands in the middle of the state.`} ${n}`,period:r?x(r):void 0,source:`${t}, ${e.office.replace(/^NWS /,``)}`}}var Sm=e=>`${e.measure_label} ${e.direction===`low`?`unusually low`:e.direction===`high`?`unusually high`:`unusual`}${e.fading?`, fading`:``}`,Z={water:`#0a0c0e`,shelf:`#10171c`,net:`#171d21`,land:`#14181b`,abroad:`#0e1113`,coast:`#4a5760`,farCoast:`#232b30`,shore:`#2f3a41`,state:`#2d363d`,region:`#5b6973`,country:`#3f4a52`,county:`#20262b`,chosen:`#e0a33a`,lit:`#d5dfe5`,warned:`#e5484d`,hatch:`#3b454c`,blank:`#15191c`},Cm=[`#b5443e`,`#8c3f3b`,`#5c3836`,`#2a3036`,`#24505a`,`#2a7684`,`#38a3b5`],wm=[`#1a2a30`,`#1e4350`,`#246272`,`#2c8496`,`#46a9ba`,`#86cdd8`],Tm={normal:{name:`Stocks against normal`,about:`Distance from the average of the same week in the last five years.`,group:`Stocks`,freq:`W`,unit:`%`},stocks:{name:`Stocks`,about:`What stood in primary storage at the end of the week.`,group:`Stocks`,freq:`W`,unit:`MMbbl`},change:{name:`Stock change on the week`,about:`Stocks now less stocks a week before.`,group:`Stocks`,freq:`W`,unit:`MMbbl`},days:{name:`Days of supply`,about:`How long month-end stocks would last at local use alone, with no new supply.`,group:`Stocks`,freq:`M`,unit:`days`},cover:{name:`Days of cover, all outflow`,about:`How long month-end stocks would last if exports and shipments to other regions went on as well as local use, with no new supply.`,group:`Stocks`,freq:`M`,unit:`days`},production:{name:`Refinery production`,about:`Output of refineries and blenders, before anything moves.`,group:`Supply and use`,freq:`W`,unit:`kb/d`},runs:{name:`Refinery utilization`,about:`Crude runs as a share of operable capacity, for all products together.`,group:`Supply and use`,freq:`W`,unit:`%`},imports:{name:`Imports`,about:`Barrels from other countries, in the region where they enter.`,group:`Supply and use`,freq:`W`,unit:`kb/d`},exports:{name:`Exports`,about:`Barrels to other countries, in the region where they leave.`,group:`Supply and use`,freq:`M`,unit:`kb/d`},demand:{name:`Implied demand`,about:`Product supplied: what left the primary system. It includes changes in stocks further down.`,group:`Supply and use`,freq:`M`,unit:`kb/d`},surplus:{name:`Production against demand`,about:`Own production as a share of what a region needs: a deficit below 100%, a surplus above it.`,group:`Supply and use`,freq:`M`,unit:`%`},receipts:{name:`Net receipts`,about:`Barrels from other regions less barrels sent to them.`,group:`Supply and use`,freq:`M`,unit:`kb/d`},tightness:{name:`Tightness score`,about:`BARREL's score from 0 to 100, worked out from reported figures. High means tight.`,group:`BARREL's own work`,freq:`W`,unit:``,evidence:`estimated`},next:{name:`Expected stock change`,about:`BARREL's estimate for the next weekly report, less the stocks in the last one.`,group:`BARREL's own work`,freq:`W`,unit:`MMbbl`,evidence:`estimated`},ahead:{name:`Forecast stock change, 4 weeks`,about:`BARREL's forecast for the report four weeks after the last one, less the stocks in the last one.`,group:`BARREL's own work`,freq:`W`,unit:`MMbbl`,evidence:`estimated`},scenario:{name:`Scenario: change in stocks`,about:`Stocks on the last day of the active scenario, less the baseline of that day. It is the result of a model.`,group:`BARREL's own work`,freq:`W`,unit:`MMbbl`,evidence:`estimated`}},Em=Object.keys(Tm),eh=e=>e!==void 0&&e in Tm,th=[`ETHANOL`,`BIODIESEL`,`RENEWABLE_DIESEL`,`OTHER_BIOFUELS`],nh=e=>e===`CRUDE`?{name:`Output against refinery runs`,own:`field production`,need:`refinery runs`}:th.includes(e)?{name:`Production against use`,own:`production`,need:`blending and other use`}:{name:`Production against demand`,own:`refinery production`,need:`implied demand`},rh=(e,t)=>e===`surplus`?nh(t).name:e===`production`&&t===`CRUDE`?`Refinery inputs`:Tm[e].name;function ih(e,t){let{own:n,need:r}=nh(t);return e===`surplus`?`Own ${n} as a share of ${r}. Below 100% a region has a deficit and needs barrels from outside. Above 100% it has a surplus.`:e===`production`&&t===`CRUDE`?`Crude that refineries process.`:Tm[e].about}var ah=(e,t)=>(e===`measure`&&t?Tm[t].evidence:void 0)??wo[e].evidence,oh=(e,t=0)=>[-5,-3,-1,1,3,5].map(n=>t+n*e),sh=(e,t)=>[0,1,2,3,4].map(n=>e+n*t),ch={CRUDE:1,GASOLINE:.4,GASOLINE_BC:.5,CBOB:.4,RBOB:.3,GASOLINE_FIN:.2,GASOLINE_CONV:.2,DISTILLATE:.4,ULSD:.4,DIST_LS:.05,DIST_HS:.1,JET:.3,RESID:.2,ETHANOL:.1};function lh(e){if(!(e>0))return 1;let t=e*.75/5,n=10**Math.floor(Math.log10(t));return([1,2,5,10].find(e=>e*n*1.000001>=t)??10)*n}function uh({colours:e,edges:t},n){let r=t.findIndex(e=>n<e);return e[r<0?e.length-1:r]}var dh={normal:`stocks`,stocks:`stocks`,change:`stocks`,days:`days_supply`,cover:`days_cover`,runs:`utilization`,production:`production`,imports:`imports`,exports:`exports`,demand:`product_supplied`,surplus:`production_cover`,receipts:`net_receipts`},fh=e=>e in dh,ph=e=>typeof e==`number`?`${O(e,`%`)}% against normal`:void 0,mh=1e3,hh=(e,t)=>`${e<mh?`of `:``}${nh(t).need}`;function gh(e,t,{product:n,monthly_period:r}){if(e===`surplus`)return t.production_cover===null?{value:null}:{value:t.production_cover,period:r,detail:hh(t.production_cover,n)};let i=t[dh[e]];if(!i)return{value:null};let{period:a,ref:o}=i,s=(e,t)=>typeof t==`number`?`${O(t,i.unit)} ${e}`:void 0;switch(e){case`normal`:return{value:i.deviation_pct,period:a,ref:o&&`${o}~vs_avg`,detail:v(i.value,i.unit)};case`stocks`:return{value:i.value,period:a,ref:o,detail:ph(i.deviation_pct)};case`change`:return{value:i.change,period:a,ref:o&&`${o}~change`,detail:`to ${v(i.value,i.unit)}`};case`runs`:case`production`:case`imports`:return{value:i.value,period:a,ref:o,detail:s(`on the week`,i.change)};case`days`:case`cover`:return{value:i.value,period:a,ref:o,detail:s(`against normal`,i.deviation)};default:return{value:i.value,period:a,ref:o,detail:s(`on the year`,i.yoy)}}}var _h=4;function vh(e,t,{board:n,nowcast:r,fans:i,result:a}){switch(e){case`ahead`:return(i??[]).flatMap(e=>{let n=e.product===t?e.points?.find(({horizon:e})=>e===_h):void 0;return n?[[e.region,{value:n.change,period:n.date,ref:n.value.ref,detail:`to ${v(n.value.value,n.value.unit)}, forecast`}]]:[]});case`tightness`:return(n?.cells??[]).filter(e=>e.product===t).map(e=>[e.region,{value:e.score,period:n.at,detail:e.band_label}]);case`next`:return(r?.rows??[]).filter(e=>e.measure===`stocks`&&e.product===t&&e.estimate).map(({region:e,change:t,unit:n,estimate:r})=>[e,{value:t,period:r.period,ref:r.ref,detail:`to ${v(r.value,n)}, estimate`}]);case`scenario`:{let e=(a?.overlay.cells??[]).filter(e=>e.product===t),n=a?.overlay.end,r=e.length?[`P1`,`P2`,`P3`,`P4`,`P5`].filter(t=>!e.some(e=>e.region===t)):[];return[...e.map(e=>[e.region,{value:e.end_change,period:n,detail:`to ${v(e.end_level,`MMbbl`)}, scenario`}]),...r.map(e=>[e,{value:0,period:n,detail:`no change, scenario`}])]}}}var yh=e=>e===`normal`||e===`change`||e===`receipts`||e===`next`||e===`ahead`||e===`scenario`;function bh(e,t){let{unit:n}=Tm[e];return e===`tightness`?h(t,``,0):e===`surplus`&&t>=mh?`${h(t/100,``,0)} times`:yh(e)?n===`%`?`${O(t,n)}%`:`${O(t,n)} ${n}`:v(t,n)}var xh=[`P1A`,`P1B`,`P1C`];function Sh(e,t,n,r){let i=e=>typeof n.get(e)?.value==`number`,a=function(e){return[...xh.some(e)?xh:[`P1`],`P2`,`P3`,`P4`,`P5`]}(i).filter(i),o=a.map(e=>n.get(e).value),s=r??function(e,t,n){let{unit:r}=Tm[e];switch(e){case`normal`:return{colours:Cm,edges:oh(5),unit:r,ends:[`below normal`,`above normal`]};case`change`:case`next`:return{colours:Cm,edges:oh(ch[t]??.2),unit:r,ends:[`draw`,`build`]};case`scenario`:return{colours:Cm,edges:oh(lh(n)),unit:r,ends:[`less`,`more`]};case`ahead`:return{colours:Cm,edges:oh(lh(n)),unit:r,ends:[`draw`,`build`]};case`surplus`:return{colours:Cm,edges:oh(10,100),unit:r,ends:[`deficit`,`surplus`]};case`receipts`:return{colours:Cm,edges:oh(lh(n)),unit:r,ends:[`sends`,`receives`]};case`tightness`:return{colours:[Cm[6],Cm[5],Cm[3],Cm[1],Cm[0]],edges:[20,40,60,80],unit:r,ends:[`loose`,`tight`]};case`days`:return{colours:wm,edges:sh(10,10),unit:r,ends:[`few`,`many`]};case`cover`:return{colours:wm,edges:sh(10,5),unit:r,ends:[`few`,`many`]};case`runs`:return{colours:wm,edges:sh(75,5),unit:r,ends:[`low`,`high`]};default:{let e=lh(n);return{colours:wm,edges:sh(e,e),unit:r,ends:[`small`,`large`]}}}}(e,t,Math.max(0,...o.map(Math.abs))),c=a.map(e=>n.get(e).period).filter(e=>typeof e==`string`).sort().at(-1)??null,{freq:l,unit:u}=Tm[e],d={};for(let t of a){let{value:r,period:i=null,ref:a=null,detail:o}=n.get(t),u=i&&c&&i<c;d[t]={value:r,text:bh(e,r),detail:[o,u&&y(i,l)].filter(Boolean).join(`, `)||void 0,color:uh(s,r),period:i,ref:a}}let f=rh(e,t);return{id:e,title:f,scale:s,period:c,regions:d,map:{title:f,unit:u,regions:d,...e===`scenario`&&{isScenario:!0}}}}function Ch(e,t,n={}){let r=new Map(fh(e)?t.regions.map(n=>[n.id,gh(e,n,t)]):vh(e,t.product,n)),i=Sh(e,t.product,r);return Object.keys(i.regions).length?i:null}function wh(e,t,{nowcast:n,fans:r,result:i,resting:a}={}){if(e===`tightness`)return null;if(e===`scenario`)return i?null:a?`A scenario starts from the latest data, so the past has none.`:`No scenario is active.`;if(e===`ahead`)return!r||r.some(e=>e.available)?null:r.find(e=>e.reason)?.reason??`BARREL has no forecast for this product.`;if(e===`next`)return!n||n.rows.some(e=>e.measure===`stocks`&&e.product===t.product&&e.region!==`US`&&e.estimate)?null:n.reason??`BARREL makes no weekly estimate for this product.`;let o=t.regions.filter(e=>e.id!==`US`).map(n=>gh(e,n,t).value);return o.some(e=>typeof e==`number`)?e===`demand`&&!o.some(e=>e)?`EIA counts no final use of this product. It becomes part of other fuels.`:null:e===`surplus`?`BARREL does not compare the two for parts of gasoline or for all petroleum, because the same barrel would count twice.`:`EIA does not publish this for the regions${Tm[e].freq===`W`?` every week`:``}.`}var Th=(e,t)=>t.regions.flatMap(({id:t,[e]:n})=>{let r=n?.ref?.startsWith(`series:W.`)&&t!==`US`?n.ref.slice(7).split(`@`)[0]:void 0;return r?[r]:[]}),Eh=[`normal`,`change`,`runs`];function eg(e,t,n,r,i){let a=new Map,o=t.dates[n];if(e===`normal`||e===`change`||e===`stocks`)for(let r of t.stocks){if(r.kind!==`region`)continue;let i=r.values[n]??null,s=r.values[n-1]??null,c=e===`normal`?r.deviation_pct[n]:e===`stocks`?i:i===null||s===null?null:i-s;a.set(r.id,{value:c,period:o,detail:e===`stocks`?ph(r.deviation_pct[n]):`${e===`change`?`to `:``}${v(i,t.unit)}`})}else if(e===`runs`)for(let e of t.utilization)a.set(e.id,{value:e.values[n],period:o});else if(i){let n=function(e,t){let n=0,r=e.length;for(;n<r;){let i=n+r>>1;e[i]<=t?n=i+1:r=i}return n-1}(i.dates,i.freq===`M`?A(o,`M`):o),r=i.dates[n],s=r!==void 0&&Date.parse(o)-Date.parse(r)<(i.freq===`M`?62:13)*864e5;for(let[o,c]of Object.entries(i.regions)){let i=s?c[n]:null;a.set(o,{value:i,period:r,detail:e===`surplus`&&typeof i==`number`?hh(i,t.product):void 0})}}return Sh(e,t.product,a,r)}function tg({scenario:e,production:t,overlay:n},r,i,a=!1){let o={},s=(e,t)=>{o[e]=Math.min(1,Math.max(o[e]??0,t))};for(let n of e.shocks??[])if(n.enabled!==!1&&(n.type===`refinery_outage`&&n.refinery_id&&s(n.refinery_id,(n.share_pct??100)/100),n.type===`hurricane`&&n.refinery_ids?.forEach(e=>s(e,1)),n.type===`unit_outage`&&n.refinery_id)){let e=i?.refineries.find(e=>e.id===n.refinery_id),r=t.find(e=>e.shock===n.id)?.crude_rate;e&&r!==void 0&&s(e.id,Math.max(0,r*1e3)/e.capacity_bcd)}let c=n.cells.filter(e=>e.product===r);return{name:n.name,day:n.end,alone:a&&c.length>0,outages:o,limits:[],stocks:Object.fromEntries(c.map(e=>[e.region,{base:e.end_level-e.end_change,scenario:e.end_level}])),movements:Object.fromEntries(n.corridors.filter(e=>e.product===r).map(e=>[`${e.origin}>${e.destination}`,{base:e.baseline,scenario:e.scenario}]))}}var ng=e=>!!e&&`movements`in e;function rg({metadata:e,features:t},n){let r=n.slice(0,4),i=`${n}T24:00Z`;return t.flatMap(({properties:{id:t,name:n,times:a,wind_kt:o},geometry:s})=>{if(!a[0]?.startsWith(r)||a[0]>i)return[];let c=a.flatMap((e,t)=>{let n=s.coordinates[t],r=o[t];return n&&typeof r==`number`&&e<=i?[[n[0],n[1],r,e]]:[]});return c.length?[{id:t,name:n,active:!1,points:c,source:e.source}]:[]})}function ig({storms:{records:e,source:t}}){return e.flatMap(e=>e.lon===null||e.lat===null||e.wind_kt===null?[]:[{id:e.id,name:e.name,active:!0,points:[[e.lon,e.lat,e.wind_kt,e.observed_at??e.retrieved_at]],source:t}])}var ag=async()=>{let e=await us(`storms.json`);if(!e.ok)throw Error(`The storm tracks did not load (${e.status}).`);return await e.json()},og=e=>Object.fromEntries(e.regions.flatMap(e=>typeof e.utilization?.value==`number`?[[e.id,e.utilization.value]]:[])),sg=(e,t)=>Object.fromEntries(e.utilization.flatMap(e=>{let n=e.values[t];return typeof n==`number`?[[e.id,n]]:[]})),cg=[`P1`,`P2`,`P3`,`P4`,`P5`],lg=133,ug={days:`days_supply`,cover:`days_cover`,exports:`exports`,demand:`product_supplied`,receipts:`net_receipts`},dg=(e,t)=>{let n=Math.round(t);return n>=e.dates.length-1?null:e.dates[Math.max(0,n)]??null},fg=4,pg=[`hex`,`terminal`,`fundamentals`,`flows`],mg=3.1,hg=2.6,gg=.55,_g=.35,vg=1e3/30,yg=30,bg=class{canvas=document.createElement(`canvas`);scene=new ea;camera=new ns;renderer;labels=null;ground=null;isReady=!1;isCoarse=!1;reducedMotion=matchMedia(`(prefers-reduced-motion: reduce)`).matches;host=null;stack=[];switches=new Map;listeners=new Map;mix={hex:1,terminal:0,fundamentals:0,flows:0};mode=`hex`;detail=0;wantsDetail=!1;playing=!0;frozen=null;time=0;last=0;raf=0;timer=0;quality=`high`;slow=0;pointer=null;hovered=null;announced=``;unbind;observer=new ResizeObserver(()=>this.resize());stats={frames:0,milliseconds:0,triangles:0,calls:0};constructor(){this.renderer=new Cp({canvas:this.canvas,antialias:!0,powerPreference:`high-performance`,stencil:!0}),this.renderer.setClearColor(`#0a1119`,1),this.renderer.info.autoReset=!1;let e=this.renderer.getContext().getExtension(`WEBGL_provoking_vertex`);e?.provokingVertexWEBGL(e.FIRST_VERTEX_CONVENTION_WEBGL),this.canvas.tabIndex=0,this.canvas.setAttribute(`role`,`application`),this.canvas.setAttribute(`aria-label`,`Map of the United States petroleum system. Arrow keys move, plus and minus zoom, Shift with the arrow keys turns and tilts.`),Object.assign(this.canvas.style,{position:`absolute`,inset:`0`,width:`100%`,height:`100%`,touchAction:`none`,outlineOffset:`-2px`}),this.canvas.addEventListener(`webglcontextlost`,e=>e.preventDefault()),this.canvas.addEventListener(`webglcontextrestored`,()=>this.invalidate()),this.unbind=function(e){let{canvas:t,camera:n}=e,r=new Map,i=[0,0],a=!1,o=!1,s=[],c=new AbortController,l=(e,n,r=!0)=>t.addEventListener(e,n,{signal:c.signal,passive:r}),u=e=>{let n=t.getBoundingClientRect();return[e.clientX-n.left,e.clientY-n.top]},d=()=>{let[e,t]=[...r.values()];return{middle:[(e[0]+t[0])/2,(e[1]+t[1])/2],gap:Math.hypot(t[0]-e[0],t[1]-e[1]),angle:Math.atan2(t[1]-e[1],t[0]-e[0])}};l(`pointerdown`,e=>{t.setPointerCapture(e.pointerId),r.set(e.pointerId,u(e)),r.size>1||(i=u(e),a=!1,o=e.button===2||e.ctrlKey,s=[{at:i,time:e.timeStamp}],n.release(0,0))}),l(`pointermove`,c=>{let l=u(c),f=r.get(c.pointerId);if(!f)return e.hoverAt(l);if(r.size===2){let e=d();r.set(c.pointerId,l);let t=d();n.panBy(e.middle,t.middle),n.zoomBy(t.gap/Math.max(e.gap,1),...t.middle),n.turnBy((e.angle-t.angle)*180/Math.PI,0),a=!0}else{if(!a&&Math.hypot(l[0]-i[0],l[1]-i[1])<fg)return;a||e.hoverAt(null),a=!0,t.style.cursor=`grabbing`,o?n.turnBy((l[0]-f[0])*.3,(f[1]-l[1])*.25):n.panBy(f,l),r.set(c.pointerId,l),s=[...s.slice(-4),{at:l,time:c.timeStamp}]}e.invalidate()});let f=i=>{if(!r.delete(i.pointerId)||r.size)return;if(t.style.cursor=``,!a){i.type===`pointerup`&&i.button===0&&e.clickAt(u(i));return}let c=s[0],l=s.at(-1);if(o||!c||!l||i.timeStamp-l.time>60||l.time<=c.time||e.reducedMotion)return;let d=n.groundAt(...c.at),f=n.groundAt(...l.at),p=(l.time-c.time)/1e3;d&&f&&n.release((d[0]-f[0])/p,(d[1]-f[1])/p),e.invalidate()};return l(`pointerup`,f),l(`pointercancel`,f),l(`pointerleave`,()=>e.hoverAt(null)),l(`contextmenu`,e=>e.preventDefault(),!1),l(`wheel`,t=>{t.preventDefault();let r=t.deltaY*(t.deltaMode===1?18:t.deltaMode===2?400:1);n.zoomBy(Math.exp(-Math.max(-400,Math.min(400,r))*(t.ctrlKey?.01:.0018)),...u(t)),e.invalidate()},!1),l(`dblclick`,t=>{n.zoomBy(t.shiftKey?.5:2,...u(t)),e.invalidate()}),l(`keydown`,t=>{if(t.altKey||t.metaKey||t.ctrlKey)return;let r={ArrowLeft:()=>t.shiftKey?n.turnBy(-12,0):n.nudge(-90,0),ArrowRight:()=>t.shiftKey?n.turnBy(12,0):n.nudge(90,0),ArrowUp:()=>t.shiftKey?n.turnBy(0,6):n.nudge(0,-90),ArrowDown:()=>t.shiftKey?n.turnBy(0,-6):n.nudge(0,90),"+":()=>n.zoomBy(1.5),"=":()=>n.zoomBy(1.5),"-":()=>n.zoomBy(1/1.5),Home:()=>e.flyTo(n.home())}[t.key];r&&(t.preventDefault(),t.stopPropagation(),r(),e.invalidate())},!1),()=>c.abort()}(this)}add(e){this.stack.push(e),e.object&&(e.object.renderOrder=Object.keys(wo).indexOf(e.id),this.scene.add(e.object)),this.invalidate()}remove(e){let t=this.stack.findIndex(t=>t.id===e);if(t<0)return;let[n]=this.stack.splice(t,1);n.object&&this.scene.remove(n.object),n.dispose(),this.invalidate()}get(e){return this.stack.find(t=>t.id===e)}async prepare(e,t=!1){let{renderer:n,camera:r,scene:i,frame:a}=this,o=e=>Promise.all(e.map(e=>n.compileAsync(e,r.three,i))),s=o(e.flatMap(({object:e})=>e??[]));if(!t){await s;return}let c=[];this.aim();for(let t of e)t.object&&a.shown(t.id)&&(t.update(a),t.object.traverseVisible(e=>{`material`in e&&c.push(e)}));this.stats.frames++,await o(c)}aim(){let{camera:e}=this,{scale:t}=e.view;Object.assign(this.frame,{scale:t,bounds:e.bounds(80+60/t),detail:this.detail,mode:this.mode})}toggle(e,t){t===null?this.switches.delete(e):this.switches.set(e,t),this.invalidate()}get look(){return this.mode}setMode(e,t=!1){if(this.mode=e,t)for(let t of pg)this.mix[t]=+(t===e);this.emit(`mode`,e),this.invalidate()}flyTo(e,t){this.camera.flyTo(e,performance.now(),this.reducedMotion?0:t),this.invalidate()}play(e){this.playing=e,this.invalidate()}freeze(e){this.frozen=e,this.invalidate()}write(e){this.labels?.canvas.remove(),this.labels=e,this.host&&(this.host.append(e.canvas),this.resize())}attach(e){this.host!==e&&(this.detach(),this.host=e,e.append(this.canvas),this.labels&&e.append(this.labels.canvas),this.observer.observe(e),this.resize())}detach(){this.observer.disconnect(),cancelAnimationFrame(this.raf),clearTimeout(this.timer),this.raf=this.timer=0,this.canvas.remove(),this.labels?.canvas.remove(),this.host=null}dispose(){this.detach(),this.unbind();for(let{id:e}of[...this.stack])this.remove(e);this.renderer.dispose()}on(e,t){let n=this.listeners.get(e)??new Set;return this.listeners.set(e,n),n.add(t),()=>n.delete(t)}emit(e,t){this.listeners.get(e)?.forEach(e=>e(t))}pick([e,t]){let n=null;for(let r=this.stack.length-1;r>=0;r--){let i=this.stack[r],a=i.pick&&this.frame.shown(i.id)>.5?i.pick(e,t,this.frame):null;a&&(!n||a.distance<n.distance)&&(n=a)}return n}card(e){return this.get(e.layer)?.card?.(e)??null}list(){return this.stack.filter(e=>e.list&&this.frame.shown(e.id)>.5).flatMap(e=>[...e.list(this.frame)]).sort((e,t)=>t.weight-e.weight)}hoverAt(e){this.pointer=e,this.invalidate()}clickAt(e){this.emit(`click`,this.pick(e))}updateHover(){let e=this.pointer&&!this.frame.moving?this.pick(this.pointer):null;(e?.id!==this.hovered?.id||e?.layer!==this.hovered?.layer)&&(this.hovered=e,this.canvas.style.cursor=e&&e.kind!==`region`?`pointer`:``,this.emit(`hover`,e))}invalidate(){this.host&&!this.raf&&(clearTimeout(this.timer),this.timer=0,this.raf=requestAnimationFrame(this.tick))}resize(){if(!this.host)return;let{clientWidth:e,clientHeight:t}=this.host;if(!e||!t)return;let n=Math.min(devicePixelRatio,1.5)*{high:1,medium:.85,low:.7}[this.quality];this.renderer.setPixelRatio(n),this.renderer.setSize(e,t,!1),this.renderer.getDrawingBufferSize(U.uCanvas.value),this.labels?.resize(e,t,Math.min(devicePixelRatio,2)),this.camera.resize(e,t),this.invalidate()}frame={time:0,dt:0,view:this.camera.view,camera:this.camera,scale:1,bounds:[0,0,0,0],detail:0,mode:`hex`,mix:this.mix,quality:`high`,animate:!0,moving:!1,shown:e=>{let t=wo[e];if(!t)return 1;if(!(this.switches.get(e)??t.on))return 0;let n=0;for(let e of pg)n+=this.mix[e]*t.modes[e];return n<.004?0:n}};tick=e=>{if(this.raf=0,!this.host)return;let t=performance.now(),n=e-this.last,r=Math.min(n/1e3,.1);this.last=e;let i=this.camera.step(r,e),a=this.easeMode(r),o=this.easeDetail(r);i&&this.watchSpeed(n),U.uRelief.value=this.mix.hex+this.mix.fundamentals;let s=this.ground?.(this.camera.view.x,this.camera.view.y),c=s?(s.z0+(s.z1-s.z0)*this.detail)*U.uRelief.value:0,l=this.camera.lift(c,this.isReady?r:1),u=this.playing&&!this.reducedMotion&&this.frozen===null;u&&(this.time+=r);let{frame:d,camera:f}=this;this.aim(),Object.assign(d,{time:this.frozen??this.time,dt:r,quality:this.quality,animate:u,moving:i}),U.uTime.value=d.time,U.uScale.value=d.scale,U.uDetail.value=this.detail,U.uFocus.value.set(f.view.x,f.view.y),U.uReach.value=Math.hypot(f.width,f.height)/f.view.scale;let p=!1;for(let e of this.stack){let t=d.shown(e.id)>0;e.object&&(e.object.visible=t),(t||e.isNeeded?.(d))&&e.update(d)&&(p=!0)}this.renderer.info.reset(),this.renderer.render(this.scene,f.three),this.labels?.draw(d,this.stack)&&(p=!0),this.updateHover();let{render:m}=this.renderer.info;Object.assign(this.stats,{frames:this.stats.frames+1,milliseconds:performance.now()-t,triangles:m.triangles,calls:m.calls}),this.announce(),i||l||a||o?this.invalidate():p&&u&&(this.timer=window.setTimeout(()=>{this.timer=0,this.invalidate()},Math.max(vg-(performance.now()-e),4)))};easeMode(e){let t=e/gg,n=!1;for(let e of pg){let r=+(e===this.mode),i=r-this.mix[e];i!==0&&(this.mix[e]=Math.abs(i)<=t?r:this.mix[e]+Math.sign(i)*t,n=!0)}return n}easeDetail(e){let{scale:t}=this.camera.view;this.wantsDetail=!this.isCoarse&&(this.wantsDetail?t>hg:t>mg);let n=+!!this.wantsDetail,r=n-this.detail,i=e/_g;return r!==0&&(this.detail=Math.abs(r)<=i?n:this.detail+Math.sign(r)*i,!0)}watchSpeed(e){if(!(e>200)&&(this.slow=Math.max(0,this.slow+(e>yg?1:-.5)),!(this.slow<24))){if(this.slow=0,this.quality===`low`)return this.emit(`slow`,void 0);this.quality=this.quality===`high`?`medium`:`low`,this.resize()}}announce(){let{x:e,y:t,scale:n,bearing:r,pitch:i}=this.camera.view,a=[e.toFixed(1),t.toFixed(1),n.toPrecision(4),r.toFixed(1),i.toFixed(1)].join();a!==this.announced&&(this.announced=a,this.emit(`view`,{x:e,y:t,scale:n,bearing:r,pitch:i}))}ready(){this.isReady=!0,this.emit(`ready`,void 0)}},xg=e=>(e%360+540)%360-180;function Sg({x:e,y:t,scale:n,bearing:r,pitch:i}){return[e.toFixed(1),t.toFixed(1),n.toPrecision(4),xg(r).toFixed(1),i.toFixed(1)].map(e=>String(Number(e)+0)).join(`_`)}var Cg=.04;function wg(e){let t=e.split(`_`).map(e=>e.trim()===``?NaN:Number(e));if(t.length!==5||!t.every(Number.isFinite))return null;let[n,r,i,a,o]=t;return n>=G.x0&&n<=G.x1&&r>=G.y0&&r<=G.y1&&i>=Cg&&i<=di[1]&&o>=0&&o<=60?{x:n,y:r,scale:i,bearing:xg(a),pitch:o}:null}var Tg=e=>pg.find(t=>t===e)??null,Eg=e=>wo[e];function e_(e,t={}){return Object.keys(wo).filter(n=>e[n]!==void 0&&e[n]!==(t[n]??Eg(n).on)).map(t=>e[t]?t:`-${t}`).join(`_`)}function t_(e,t={}){let n={...t};for(let r of e.split(`_`)){let e=!r.startsWith(`-`),i=e?r:r.slice(1),a=Eg(i);a&&!a.fixed&&(t[i]??a.on)!==e&&(n[i]=e)}return n}var n_=(e,t)=>e[t]??Eg(t).on,r_={none:0,ocean:1,shelf:2,lake:3,crop:4,grass:5,shrub:6,desert:7,deciduous:8,evergreen:9,mixed:10,wetland:11,urban:12,ice:13,foreign:14},i_={flat:0,hills:1,mountains:2,peaks:3},a_={u32:Uint32Array,i16:Int16Array,u8:Uint8Array},o_=class{grid;count;chunks;cell;elev;rough;cover;relief;region;state;forest;urban;coast;slot;constructor(e,t,n){this.grid=new pi(e.radius,e.cols,e.rows),this.count=e.count,this.chunks=e.chunks;let r={},i=0;for(let[a,o]of t){let t=new a_[o](n,i,e.count);r[a]=t,i+=t.byteLength}let a=t=>{if(!r[t])throw Error(`The terrain file ${e.file} has no field "${t}".`);return r[t]};this.cell=a(`cell`),this.elev=a(`elev`),this.rough=a(`rough`),this.cover=a(`cover`),this.relief=a(`relief`),this.region=a(`region`),this.state=a(`state`),this.forest=a(`forest`),this.urban=a(`urban`),this.coast=a(`coast`),this.slot=new Int32Array(this.grid.size).fill(-1),this.cell.forEach((e,t)=>{this.slot[e]=t})}at(e,t){let n=this.grid.cellAt(e,t);return n<0?-1:this.slot[n]}slotOf(e){return e<0?-1:this.slot[e]}isWater(e){return this.cover[e]<=r_.lake}top(e){let t=this.cover[e];return t===r_.lake?vi(this.elev[e])+gi:t<r_.lake?gi:vi(this.elev[e])}},s_=class{manifest;coarse;fine;constructor(e,t,n){this.manifest=e,this.coarse=t,this.fine=n}ground(e,t){let n=this.coarse.at(e,t),r=this.fine.at(e,t),i=n<0?gi:this.coarse.top(n);return{z0:i,z1:r<0?i:this.fine.top(r)}}regionAt(e,t){let n=this.fine.at(e,t),r=n<0?this.coarse.at(e,t):-1,i=n>=0?this.fine.region[n]:r>=0?this.coarse.region[r]:0;return i?this.manifest.regions[i]:null}};async function c_(){let e=async e=>{let t=await us(`hex/${e}`);if(!t.ok)throw Error(`Could not load ${e} (${t.status}).`);return t},t=await(await e(`manifest.json`)).json(),n=await Promise.all(t.levels.map(async n=>new o_(n,t.fields,await(await e(`${n.file}?v=${encodeURIComponent(t.built)}`)).arrayBuffer())));return new s_(t,n[0],n[1])}var l_=new wa(new Uint8Array([128]),1,1,yr);l_.needsUpdate=!0;var u_={value:l_},d_=`
${rn}
${wi}
uniform sampler2D uHills, uTakeover;
uniform float uShown;
varying vec2 vWorld;
flat varying float vTag;

/** The tag of a piece of land. Fine land for close views carries the same tag, only 10 higher. */
float tagOf() { return vTag > 10.0 - 0.5 ? vTag - 10.0 : vTag; }
float shareAt(vec2 world) { return texelFetch(uTakeover, ivec2((world - vec2(${G.x0}.0, ${G.y0}.0)) / 160.0), 0).r; }
/** How far fine land has taken over here, 0 to 1. A pixel on the side of a square still belongs to the usual land, or a seam would show. */
float takenOver() {
  if (uScale < 3.0) return 0.0; // Fine land is only there for close views.
  vec2 pixel = fwidth(vWorld);
  return min(min(shareAt(vWorld + vec2(pixel.x, 0.0)), shareAt(vWorld - vec2(pixel.x, 0.0))), min(shareAt(vWorld + vec2(0.0, pixel.y)), shareAt(vWorld - vec2(0.0, pixel.y))));
}
/** Fine land fades in over the usual one, and then the usual one goes. So no sea shines through. */
float handover() {
  if (vTag < 0.5) return 1.0;
  return vTag > 10.0 - 0.5 ? min(2.0 * shareAt(vWorld), 1.0) : 1.0 - max(2.0 * takenOver() - 1.0, 0.0);
}

/** Place on a picture that covers the whole map plane. */
vec2 onPlane() { return (vWorld - vec2(${G.x0}.0, ${G.y0}.0)) / vec2(${G.x1-G.x0}.0, ${G.y1-G.y0}.0); }

/** Light and shade of the hills: 0 on flat ground, up to 1 on slopes that face the sun and down to -1 on those that do not. */
float hill() {
  vec2 at = onPlane();
  if (any(lessThan(at, vec2(0.0))) || any(greaterThan(at, vec2(1.0)))) return 0.0;
  // The sea is black in this picture. Without the last step its colour would run into the coast.
  float tone = texture(uHills, at).r;
  // One pixel of the picture is two kilometres. Close up that is only a smudge, so the hills step back.
  return (tone * 2.0 - 1.0) * smoothstep(0.12, 0.34, tone) * mix(1.0, 0.3, smoothstep(2.0, 8.0, uScale));
}
`;function f_(e,t,n={},r=0){let i=new ge({uniforms:{...U,uHills:u_,uTakeover:{value:ya},uShown:{value:1},uLift:{value:0},...n},vertexShader:`
      ${rn}
      attribute float tag;
      uniform float uLift;
      varying vec2 vWorld;
      flat varying float vTag;
      void main() {
        vWorld = position.xy;
        vTag = tag;
        gl_Position = projectionMatrix * viewMatrix * vec4(position.xy, uLift, 1.0);
        // Move the depth a little towards the reader. One amount for the whole picture: some corners lie behind the
        // camera, and an amount for each corner would bend the area there.
        float away = (viewMatrix * vec4(uFocus, 0.0, 1.0)).z;
        gl_Position.z += 1.5 / uScale * projectionMatrix[3][2] / (away * away) * gl_Position.w;
      }`,fragmentShader:`${d_}${t}`,transparent:!0,depthWrite:!1}),a=new hn(p_(e),i);return a.frustumCulled=!1,a.renderOrder=r,a}function p_({points:e,tags:t,index:n}){let r=new bt;return r.setAttribute(`position`,new dt(e,2)),r.setAttribute(`tag`,new dt(t,1)),r.setIndex(new dt(n,1)),r.boundingSphere=new Ct,r}var m_=(e,t,n,r)=>({points:new Float32Array([e,t,n,t,n,r,e,r]),tags:new Float32Array(4),index:new Uint32Array([0,1,2,0,2,3])});function h_(e,t,n=2){let r=t&&t.length,i=r?t[0]*n:e.length,a=g_(e,0,i,n,!0),o=[],s,c,l;if(!a||a.next===a.prev)return o;if(r&&(a=function(e,t,n,r){let i=[];for(let n=0,a=t.length;n<a;n++){let o=g_(e,t[n]*r,n<a-1?t[n+1]*r:e.length,r,!1);o===o.next&&(o.steiner=!0),i.push(e1(o))}i.sort(C_);for(let e=0;e<i.length;e++)n=w_(i[e],n);return n}(e,t,a,n)),e.length>80*n){s=e[0],c=e[1];let t=s,r=c;for(let a=n;a<i;a+=n){let n=e[a],i=e[a+1];n<s&&(s=n),i<c&&(c=i),n>t&&(t=n),i>r&&(r=i)}l=Math.max(t-s,r-c),l=l===0?0:32767/l}return v_(a,o,n,s,c,l,0),o}function g_(e,t,n,r,i){let a;if(i===function(e,t,n,r){let i=0;for(let a=t,o=n-r;a<n;a+=r)i+=(e[o]-e[a])*(e[a+1]+e[o+1]),o=a;return i}(e,t,n,r)>0)for(let i=t;i<n;i+=r)a=d1(i/r|0,e[i],e[i+1],a);else for(let i=n-r;i>=t;i-=r)a=d1(i/r|0,e[i],e[i+1],a);return a&&a1(a,a.next)&&(f1(a),a=a.next),a}function __(e,t){if(!e)return e;t||=e;let n=e,r;do if(r=!1,!n.steiner&&(a1(n,n.next)||i1(n.prev,n,n.next)===0)){if(f1(n),(n=t=n.prev)===n.next)break;r=!0}else n=n.next;while(r||n!==t);return t}function v_(e,t,n,r,i,a,o){if(!e)return;!o&&a&&function(e,t,n,r){let i=e;do i.z===0&&(i.z=E_(i.x,i.y,t,n,r)),i.prevZ=i.prev,i.nextZ=i.next,i=i.next;while(i!==e);i.prevZ.nextZ=null,i.prevZ=null,function(e){let t,n=1;do{let r=e,i;e=null;let a=null;for(t=0;r;){t++;let o=r,s=0;for(let e=0;e<n&&(s++,o=o.nextZ);e++);let c=n;for(;s>0||c>0&&o;)s!==0&&(c===0||!o||r.z<=o.z)?(i=r,r=r.nextZ,s--):(i=o,o=o.nextZ,c--),a?a.nextZ=i:e=i,i.prevZ=a,a=i;r=o}a.nextZ=null,n*=2}while(t>1);return e}(i)}(e,r,i,a);let s=e;for(;e.prev!==e.next;){let c=e.prev,l=e.next;if(a?b_(e,r,i,a):y_(e))t.push(c.i,e.i,l.i),f1(e),e=l.next,s=l.next;else if((e=l)===s){o?o===1?(e=x_(__(e),t),v_(e,t,n,r,i,a,2)):o===2&&S_(e,t,n,r,i,a):v_(__(e),t,n,r,i,a,1);break}}}function y_(e){let t=e.prev,n=e.next;if(i1(t,e,n)>=0)return!1;let r=t.x,i=e.x,a=n.x,o=t.y,s=e.y,c=n.y,l=Math.min(r,i,a),u=Math.min(o,s,c),d=Math.max(r,i,a),f=Math.max(o,s,c),p=n.next;for(;p!==t;){if(p.x>=l&&p.x<=d&&p.y>=u&&p.y<=f&&n1(r,o,i,s,a,c,p.x,p.y)&&i1(p.prev,p,p.next)>=0)return!1;p=p.next}return!0}function b_(e,t,n,r){let i=e.prev,a=e.next;if(i1(i,e,a)>=0)return!1;let o=i.x,s=e.x,c=a.x,l=i.y,u=e.y,d=a.y,f=Math.min(o,s,c),p=Math.min(l,u,d),m=Math.max(o,s,c),h=Math.max(l,u,d),g=E_(f,p,t,n,r),_=E_(m,h,t,n,r),v=e.prevZ,y=e.nextZ;for(;v&&v.z>=g&&y&&y.z<=_;){if(v.x>=f&&v.x<=m&&v.y>=p&&v.y<=h&&v!==i&&v!==a&&n1(o,l,s,u,c,d,v.x,v.y)&&i1(v.prev,v,v.next)>=0||(v=v.prevZ,y.x>=f&&y.x<=m&&y.y>=p&&y.y<=h&&y!==i&&y!==a&&n1(o,l,s,u,c,d,y.x,y.y)&&i1(y.prev,y,y.next)>=0))return!1;y=y.nextZ}for(;v&&v.z>=g;){if(v.x>=f&&v.x<=m&&v.y>=p&&v.y<=h&&v!==i&&v!==a&&n1(o,l,s,u,c,d,v.x,v.y)&&i1(v.prev,v,v.next)>=0)return!1;v=v.prevZ}for(;y&&y.z<=_;){if(y.x>=f&&y.x<=m&&y.y>=p&&y.y<=h&&y!==i&&y!==a&&n1(o,l,s,u,c,d,y.x,y.y)&&i1(y.prev,y,y.next)>=0)return!1;y=y.nextZ}return!0}function x_(e,t){let n=e;do{let r=n.prev,i=n.next.next;!a1(r,i)&&o1(r,n,n.next,i)&&l1(r,i)&&l1(i,r)&&(t.push(r.i,n.i,i.i),f1(n),f1(n.next),n=e=i),n=n.next}while(n!==e);return __(n)}function S_(e,t,n,r,i,a){let o=e;do{let e=o.next.next;for(;e!==o.prev;){if(o.i!==e.i&&r1(o,e)){let s=u1(o,e);o=__(o,o.next),s=__(s,s.next),v_(o,t,n,r,i,a,0),v_(s,t,n,r,i,a,0);return}e=e.next}o=o.next}while(o!==e)}function C_(e,t){let n=e.x-t.x;return n===0&&(n=e.y-t.y)===0&&(n=(e.next.y-e.y)/(e.next.x-e.x)-(t.next.y-t.y)/(t.next.x-t.x)),n}function w_(e,t){let n=function(e,t){let n=t,r=e.x,i=e.y,a=-1/0,o;if(a1(e,n))return n;do{if(a1(e,n.next))return n.next;if(i<=n.y&&i>=n.next.y&&n.next.y!==n.y){let e=n.x+(i-n.y)*(n.next.x-n.x)/(n.next.y-n.y);if(e<=r&&e>a&&(a=e,o=n.x<n.next.x?n:n.next,e===r))return o}n=n.next}while(n!==t);if(!o)return null;let s=o,c=o.x,l=o.y,u=1/0;n=o;do{if(r>=n.x&&n.x>=c&&r!==n.x&&t1(i<l?r:a,i,c,l,i<l?a:r,i,n.x,n.y)){let t=Math.abs(i-n.y)/(r-n.x);l1(n,e)&&(t<u||t===u&&(n.x>o.x||n.x===o.x&&T_(o,n)))&&(o=n,u=t)}n=n.next}while(n!==s);return o}(e,t);if(!n)return t;let r=u1(n,e);return __(r,r.next),__(n,n.next)}function T_(e,t){return i1(e.prev,e,t.prev)<0&&i1(t.next,e,e.next)<0}function E_(e,t,n,r,i){return e=(e-n)*i|0,t=(t-r)*i|0,e=(e|e<<8)&0xff00ff,e=(e|e<<4)&0xf0f0f0f,e=(e|e<<2)&858993459,e=(e|e<<1)&0x55555555,t=(t|t<<8)&0xff00ff,t=(t|t<<4)&0xf0f0f0f,t=(t|t<<2)&858993459,t=(t|t<<1)&0x55555555,e|t<<1}function e1(e){let t=e,n=e;do(t.x<n.x||t.x===n.x&&t.y<n.y)&&(n=t),t=t.next;while(t!==e);return n}function t1(e,t,n,r,i,a,o,s){return(i-o)*(t-s)>=(e-o)*(a-s)&&(e-o)*(r-s)>=(n-o)*(t-s)&&(n-o)*(a-s)>=(i-o)*(r-s)}function n1(e,t,n,r,i,a,o,s){return(e!==o||t!==s)&&t1(e,t,n,r,i,a,o,s)}function r1(e,t){return e.next.i!==t.i&&e.prev.i!==t.i&&!function(e,t){let n=e;do{if(n.i!==e.i&&n.next.i!==e.i&&n.i!==t.i&&n.next.i!==t.i&&o1(n,n.next,e,t))return!0;n=n.next}while(n!==e);return!1}(e,t)&&(l1(e,t)&&l1(t,e)&&function(e,t){let n=e,r=!1,i=(e.x+t.x)/2,a=(e.y+t.y)/2;do n.y>a!=n.next.y>a&&n.next.y!==n.y&&i<(n.next.x-n.x)*(a-n.y)/(n.next.y-n.y)+n.x&&(r=!r),n=n.next;while(n!==e);return r}(e,t)&&(i1(e.prev,e,t.prev)||i1(e,t.prev,t))||a1(e,t)&&i1(e.prev,e,e.next)>0&&i1(t.prev,t,t.next)>0)}function i1(e,t,n){return(t.y-e.y)*(n.x-t.x)-(t.x-e.x)*(n.y-t.y)}function a1(e,t){return e.x===t.x&&e.y===t.y}function o1(e,t,n,r){let i=c1(i1(e,t,n)),a=c1(i1(e,t,r)),o=c1(i1(n,r,e)),s=c1(i1(n,r,t));return!!(i!==a&&o!==s||i===0&&s1(e,n,t)||a===0&&s1(e,r,t)||o===0&&s1(n,e,r)||s===0&&s1(n,t,r))}function s1(e,t,n){return t.x<=Math.max(e.x,n.x)&&t.x>=Math.min(e.x,n.x)&&t.y<=Math.max(e.y,n.y)&&t.y>=Math.min(e.y,n.y)}function c1(e){return e>0?1:e<0?-1:0}function l1(e,t){return i1(e.prev,e,e.next)<0?i1(e,t,e.next)>=0&&i1(e,e.prev,t)>=0:i1(e,t,e.prev)<0||i1(e,e.next,t)<0}function u1(e,t){let n=p1(e.i,e.x,e.y),r=p1(t.i,t.x,t.y),i=e.next,a=t.prev;return e.next=t,t.prev=e,n.next=i,i.prev=n,r.next=n,n.prev=r,a.next=r,r.prev=a,r}function d1(e,t,n,r){let i=p1(e,t,n);return r?(i.next=r.next,i.prev=r,r.next.prev=i,r.next=i):(i.prev=i,i.next=i),i}function f1(e){e.next.prev=e.prev,e.prev.next=e.next,e.prevZ&&(e.prevZ.nextZ=e.nextZ),e.nextZ&&(e.nextZ.prevZ=e.prevZ)}function p1(e,t,n){return{i:e,x:t,y:n,prev:null,next:null,z:0,prevZ:null,nextZ:null,steiner:!1}}var m1=class{static triangulate(e,t,n=2){return h_(e,t,n)}};async function h1(e){let t=await us(`base/${e}`);if(!t.ok)throw Error(`Could not load the map file ${e} (${t.status}).`);return(await t.json()).features}var g1=({geometry:{type:e,coordinates:t}})=>e===`Polygon`?[t]:e===`MultiPolygon`?t:[],_1=({geometry:{type:e,coordinates:t}})=>e===`LineString`?[t]:e===`MultiLineString`?t:[],v1=(e,t=q)=>e.map(e=>t(e[0],e[1]));function y1(e){let t=[1/0,1/0,-1/0,-1/0];for(let n of e)for(let[e,r]of n)e<t[0]&&(t[0]=e),r<t[1]&&(t[1]=r),e>t[2]&&(t[2]=e),r>t[3]&&(t[3]=r);return t}var b1=(e,t,n,r,i)=>({code:e,name:t,region:n,polygons:r,label:i,box:y1(r.map(e=>e[0]))}),x1=async()=>(await h1(`us_states.geojson`)).map(e=>{let{postal:t,name:n,padd:r,label_lon:i,label_lat:a}=e.properties,o=g1(e).map(e=>e.map(e=>v1(e))),s=mi.find(({id:e})=>e===t)?.rect;return b1(t,n,((e,t)=>rm[e]??t)(t,r),s?C1(o,s):o,q(i,a))});function S1(e,[t,n,r,i]){let a=e,o=[[0,t,1],[0,r,-1],[1,n,1],[1,i,-1]];for(let[e,t,n]of o){let r=a;a=[];for(let i=0;i<r.length;i++){let o=r[(i+r.length-1)%r.length],s=r[i],c=(o[e]-t)*n>=0,l=(s[e]-t)*n>=0;if(c!==l){let n=(t-o[e])/(s[e]-o[e]),r=o[1-e]+(s[1-e]-o[1-e])*n;a.push(e===0?[t,r]:[r,t])}l&&a.push(s)}}return a.length>2&&a.push(a[0]),a.length>3?a:[]}function C1(e,t){return e.map(e=>e.map(e=>S1(e,t)).filter(e=>e.length)).filter(e=>e.length)}var w1=({rect:e,source:t,scale:n,projection:r})=>(i,a)=>{let[o,s]=r.forward(i,a);return[(e[0]+e[2])/2+(o-t[0])*n,(e[1]+e[3])/2+(s-t[1])*n]},T1=[-4200,-1500,4200,4700];function E1(e,t,n,r){let i=g1(n),[a]=mi,o=C1(i.map(e=>e.map(e=>v1(e,mn))),T1),s=o.length?[b1(e,t,``,o,r)]:[];if([`CA-BC`,`CA-YT`,`CA-NT`].includes(e)){let t=C1(i.map(e=>e.map(e=>v1(e,w1(a)))),a.rect);t.length&&s.push(b1(`${e}*`,``,``,t,r))}return s}var e0=async()=>(await h1(`neighbors.geojson`)).flatMap(e=>E1(e.properties.code,e.properties.name,e,mn(e.properties.label_lon,e.properties.label_lat))),t0=async()=>(await h1(`world_land.geojson`)).filter(({properties:{iso_a3:e,label_lon:t,label_lat:n}})=>![`USA`,`CAN`,`MEX`].includes(e)&&t>-98&&t<-58&&n>8&&n<34).flatMap(e=>E1(e.properties.iso_a3,e.properties.name,e,mn(e.properties.label_lon,e.properties.label_lat))),n0=async()=>(await h1(`lakes.geojson`)).flatMap(e=>{let{name:t=``,kind:n,rank:r,label_lon:i,label_lat:a}=e.properties,o=a>50&&i>-141?mn:q,s=C1(g1(e).map(e=>e.map(e=>v1(e,o))),T1);return s.length?[{name:t,rank:r,great:n===`great_lake`,polygons:s,box:y1(s.map(e=>e[0])),label:o(i,a)}]:[]});function r0(e){let t=[],n=[],r=[];for(let{polygons:i,tag:a}of e)for(let e of i){let i=[],o=[],s=t.length/2;e.forEach((e,t)=>{t&&o.push(i.length/2);for(let t=0;t<e.length-1;t++)i.push(e[t][0],e[t][1])});for(let e of m1.triangulate(i,o))r.push(s+e);for(let e=0;e<i.length;e++)t.push(i[e]);for(let e=0;e<i.length/2;e++)n.push(a)}return{points:new Float32Array(t),tags:new Float32Array(n),index:new Uint32Array(r)}}function i0({box:e,polygons:t},n,r){if(n<e[0]||n>e[2]||r<e[1]||r>e[3])return!1;let i=!1;for(let e of t)for(let t of e)for(let e=1;e<t.length;e++){let a=t[e-1],o=t[e];a[1]>r!=o[1]>r&&n<a[0]+(r-a[1])/(o[1]-a[1])*(o[0]-a[0])&&(i=!i)}return i}function a0({polygons:e},t,n){let r=1/0;for(let i of e)for(let e of i)for(let i=1;i<e.length;i++){let[a,o]=e[i-1],s=e[i][0]-a,c=e[i][1]-o,l=Math.min(1,Math.max(0,((t-a)*s+(n-o)*c)/(s*s+c*c||1)));r=Math.min(r,Math.hypot(a+l*s-t,o+l*c-n))}return r}function o0(e,t){let n=[],r=new Map,i=new Map,a=e=>{let t=Math.round((e[0]+6e3)*500)*1e7+Math.round((e[1]+6e3)*500),i=r.get(t);return i===void 0&&(i=n.push(e)-1,r.set(t,i)),i};e.forEach(({polygons:e},t)=>{for(let n of e)for(let e of n){let n=a(e[0]);for(let r=1;r<e.length;r++){let o=a(e[r]);if(o===n)continue;let s=Math.min(o,n)*1e6+Math.max(o,n),c=i.get(s);i.set(s,c===void 0?t:c+(t+1)*8192),n=o}}});let o=new Map;for(let[e,n]of i){let r=Math.floor(n/8192)-1,i=t(n%8192,r<0?null:r);if(!i)continue;let a=o.get(i)??[];o.set(i,a),a.push([Math.floor(e/1e6),e%1e6])}return new Map([...o].map(([e,t])=>[e,c0(t,n)]))}function s0(e){let t=[],n=new Map,r=e=>{let r=`${Math.round(e[0]*100)},${Math.round(e[1]*100)}`,i=n.get(r);return i===void 0&&(i=t.push(e)-1,n.set(r,i)),i};return c0(e.map(([e,t])=>[r(e),r(t)]),t)}function c0(e,t){let n=new Map,r=(e,t)=>{let r=n.get(e);r?r.push(t):n.set(e,[t])};for(let[t,n]of e)r(t,n),r(n,t);let i=new Set;for(let[e,t]of n)t.length===2&&i.add(e);let a=[],o=(e,t)=>{let r=n.get(e);r.splice(r.indexOf(t),1)},s=e=>{let r=[t[e]];for(let a=e;;){let e=n.get(a).at(-1);if(o(a,e),o(e,a),r.push(t[e]),a=e,!i.has(a)||!n.get(a).length)break}a.push(r)};for(let[e,t]of n)if(!i.has(e))for(;t.length;)s(e);for(let[e,t]of n)for(;t.length;)s(e);return a}var l0=()=>new Promise(e=>setTimeout(e)),u0=({properties:{fips:e,state:t},geometry:{type:n,coordinates:r}})=>{let i=(n===`Polygon`?[r]:r).map(e=>e.map(e=>v1(e)));return{fips:e,state:t,polygons:i,box:y1(i.map(e=>e[0]))}};async function d0(){let e=await h1(`us_counties.geojson`),t=new Map;for(let n of e)t.set(n.properties.state,[...t.get(n.properties.state)??[],n]);let n=[],r=[];for(let e of t.values()){let t=e.map(u0);r.push(r0(t.map(({polygons:e},t)=>({polygons:e,tag:n.length+t})))),n.push(...t),await l0()}return{list:n,at:new Map(n.map(({fips:e},t)=>[e,t])),area:function(e){let t=t=>e.reduce((e,n)=>e+t(n).length,0),n=new Float32Array(t(e=>e.points)),r=new Float32Array(t(e=>e.tags)),i=new Uint32Array(t(e=>e.index)),a=0,o=0;for(let t of e){n.set(t.points,a*2),r.set(t.tags,a);for(let e of t.index)i[o++]=e+a;a+=t.tags.length}return{points:n,tags:r,index:i}}(r)}}var f0=.2,p0=8e3,m0=.4,h0=.78,g0=`
uniform sampler2D uLooks;
void main() {
  int i = int(vTag + 0.5);
  // The last figure is 1 for a colour and 0 for the hatch, whose lines then take the colour.
  vec4 look = texelFetch(uLooks, ivec2(i % 64, i / 64), 0);
  float each = 7.0 / exp2(floor(log2(uScale) + 0.5)), at = (vWorld.x + vWorld.y) * 0.70711 / each;
  float width = max(fwidth(at), 1e-5), line = 1.0 - smoothstep(0.2, 1.1, abs(fract(at) - 0.5) / width);
  gl_FragColor = vec4(look.rgb * (1.0 + hill() * 0.35), mix(line, 1.0, look.a) * uShown);
  #include <colorspace_fragment>
}`,_0=`
uniform vec3 uSea;
void main() {
  gl_FragColor = vec4(uSea, uShown);
  #include <colorspace_fragment>
}`,v0=.4,y0=new R(Z.land),b0=new R(Z.hatch),x0=new R,S0=({counties:e})=>e.join(),C0=class{engine;id=`areas`;object=new ga;now=new Float32Array(16384);goal=new Float32Array(16384);looks=new wa(this.now,64,64,is,fa);below=new ga;sheet=null;borders=null;chosen=null;pointed=null;counties=null;isAsked=!1;isEasing=!1;map=null;strength=0;owner=new Int16Array;shape=``;places=new Map;written=[];lit=null;covers=mi.map(e=>{let[t,n,r,i]=e.rect;return{inset:e,sheet:f_(m_(t-30,n-30,r+30,i+30),_0,{uSea:{value:new R(Z.water)}}),now:0}});unhook;constructor(e,t){this.engine=e;for(let e=0;e<4096;e++)for(let t of[this.now,this.goal])t.set([y0.r,y0.g,y0.b,1],e*4);this.below.renderOrder=Object.keys(wo).indexOf(`flatland`);let n=new ga;n.renderOrder=Object.keys(wo).indexOf(`borders`)+.5,n.add(...this.covers.map(e=>e.sheet)),this.object.add(this.below,n);let r=null,i=null,a=()=>{this.lit=r??i,this.outline()};this.unhook=[t.on(`areas`,e=>this.set(e)),t.on(`pointed`,e=>{r=e?.kind===`area`?e.id:null,a()}),e.on(`hover`,e=>{i=e?.kind===`area`?e.id:null,a()})]}covered(){return this.covers.flatMap(({inset:e,now:t})=>t>.5?[`inset ${e.id}`]:[]).join()}isCut({id:e,rect:[t,n,r,i]},{camera:a}){let{width:o,height:s,view:{scale:c}}=a,l=[[t,n],[r,n],[r,i],[t,i]].map(([e,t])=>a.screenOf(e,t,0));return this.map?.chosen!==e&&(r-t)*c<v0*o&&!l.every(({x:e,y:t})=>e>=0&&e<=o&&t>=0&&t<=s)}isWritten({shown:e}){return this.map!==null&&e(this.id)>.35}set(e){this.map=e,e&&!this.isAsked&&(this.isAsked=!0,d0().then(e=>{this.counties=e,this.sheet=f_(e.area,g0,{uLooks:{value:this.looks}},3.6),this.below.add(this.sheet),this.refresh()})),this.refresh()}refresh(){let{counties:e,map:t}=this;if(e&&t){let n=t.areas.map(e=>`${e.id} ${S0(e)}`).join(`|`);n!==this.shape&&(this.shape=n,this.owner=new Int16Array(e.list.length).fill(-1),t.areas.forEach((t,n)=>{for(let r of t.counties){let t=e.at.get(r);t!==void 0&&(this.owner[t]=n)}}),this.survey(t.areas,n)),this.color(t),this.write(),this.outline()}this.engine.invalidate()}color({areas:e,lit:t}){let n=e.map(({id:e,color:n})=>(x0.set(n??b0),t&&!t.has(e)&&x0.lerp(y0,h0),[x0.r,x0.g,x0.b,+!!n]));this.owner.forEach((e,t)=>this.goal.set(n[e]??[y0.r,y0.g,y0.b,1],t*4)),this.isEasing=!0}groupOf(e){let{list:t,at:n}=this.counties;return e.counties.flatMap(e=>t[n.get(e)??-1]??[])}placeOf(e){let t=S0(e),n=this.places.get(t);if(n)return n;let r=this.groupOf(e),i=(e=>o0(e,(e,t)=>t===null?`edge`:null).get(`edge`)??[])(r),a={edge:i,...function(e,t){let n=e.map(({box:e})=>[[(e[0]+e[2])/2,(e[1]+e[3])/2],(e[2]-e[0])*(e[3]-e[1])]),r=n.reduce((e,[,t])=>e+t,0)||1,i=[0,1].map(e=>n.reduce((t,[n,r])=>t+n[e]*r,0)/r),a=[i,...n.map(([e])=>e)].filter(([t,n])=>e.some(e=>i0(e,t,n))),o={at:n[0]?.[0]??i,reach:0},s=-1/0;for(let e of a){let n=a0({polygons:[t]},...e),r=n-.2*Math.hypot(e[0]-i[0],e[1]-i[1]);r>s&&(s=r,o={at:e,reach:n})}return o}(r,i)};return this.places.set(t,a),a}async survey(e,t){let{list:n}=this.counties,r=()=>this.shape===t,i=()=>new Promise(e=>setTimeout(e)),{owner:a}=this,o=new Map,s=[];n.forEach(({state:e},t)=>o.set(e,[...o.get(e)??[],t]));for(let e of o.values())if(!(new Set(e.map(e=>a[e])).size<2)&&(s.push(...o0(e.map(e=>n[e]),(t,n)=>n!==null&&a[e[t]]!==a[e[n]]?`area`:null).get(`area`)??[]),await i(),!r()))return;this.borders?.dispose(),this.borders?.object.removeFromParent(),this.borders=new mr(s.map((e,t)=>({id:String(t),points:e,color:Z.water,width:1,opacity:.6})),{order:1}),this.object.add(this.borders.object),this.engine.invalidate();let c=performance.now();for(let t of[...e].sort((e,t)=>(t.weight??0)-(e.weight??0)))if(!this.places.has(S0(t))&&(this.placeOf(t),!(performance.now()-c<12))){if(this.write(),this.engine.invalidate(),await i(),!r())return;c=performance.now()}this.write(),this.engine.invalidate()}write(){let{areas:e,chosen:t,lit:n}=this.map??{areas:[]},r=[...e].sort((e,t)=>(t.weight??0)-(e.weight??0));this.written=r.flatMap((e,r)=>{let{id:i,name:a,text:o}=e,s=this.places.get(S0(e)),c=i===t;if(!s||n&&!n.has(i)&&!c)return[];let[l,u]=s.at,d={x:l,y:u,reach:s.reach,priority:W.region-1-Math.min(r,150)},f=o?{...d,id:`${i} near`,kind:`asset`,text:a,detail:o,from:m0}:{...d,id:`${i} near`,kind:`note`,text:a,from:m0};return c?[{...d,id:`${i} chosen`,kind:`asset`,text:o?`${a} ${o}`:a,priority:W.selected,strong:!0}]:[...o?[{...d,id:`${i} far`,kind:`asset`,text:o,to:m0}]:[],f]})}outline(){let{map:e,counties:t}=this,n=n=>t&&n?e?.areas.find(e=>e.id===n):void 0,r=n(e?.chosen),i=n(this.lit);this.chosen=this.traced(this.chosen,r,Z.chosen,2,4),this.pointed=this.traced(this.pointed,i===r?void 0:i,Z.lit,1.6,3),this.engine.invalidate()}traced(e,t,n,r,i){let a=t?`${t.id} ${S0(t)}`:``;if(e&&e.id===a)return e;if(e?.set.dispose(),e?.set.object.removeFromParent(),!t)return null;let o=new mr(this.placeOf(t).edge.map((e,t)=>({id:String(t),points:e,color:n,width:r,casing:1.5})),{order:i,coarse:4});return this.object.add(o.object),{id:a,set:o}}update(e){let t=this.map&&this.counties?1:0,n=e.animate?e.dt/f0:1,r=e.shown(this.id);if(this.strength=Math.abs(t-this.strength)<=n?t:this.strength+Math.sign(t-this.strength)*n,this.isEasing){let{now:e,goal:t}=this,r=Math.min(1,n*1.7),i=0;for(let n=0;n<e.length;n++){let a=t[n]-e[n];e[n]=Math.abs(a)<.004||r===1?t[n]:e[n]+a*r,i=Math.max(i,Math.abs(t[n]-e[n]))}this.looks.needsUpdate=!0,this.isEasing=i>0}this.sheet&&(this.sheet.visible=this.strength>0,this.sheet.material.uniforms.uShown.value=r*this.strength),this.borders?.update(e,r*this.strength),this.chosen?.set.update(e,r*this.strength),this.pointed?.set.update(e,r*this.strength);let i=!1;for(let a of this.covers){let o=t&&this.isCut(a.inset,e)?1:0;a.now=Math.abs(o-a.now)<=n?o:a.now+Math.sign(o-a.now)*n,a.sheet.visible=a.now>0,a.sheet.material.uniforms.uShown.value=r*a.now,i||=a.now!==o}return this.isEasing||i||this.strength!==t}labels(e){return this.isWritten(e)?this.written:[]}pick(e,t,n){if(!this.map||!this.counties)return null;let r=n.camera.groundAt(e,t,0),i=r&&bi(...r);if(i&&this.covers.some(e=>e.inset===i&&e.now>.5))return null;let a=r?this.counties.list.findIndex(e=>i0(e,...r)):-1,o=this.map.areas[this.owner[a]??-1];return r&&o?{kind:`area`,layer:this.id,id:o.id,x:r[0],y:r[1],distance:p0}:null}card({id:e}){return this.map?.areas.find(t=>t.id===e)?.card??null}dispose(){this.unhook.forEach(e=>e()),this.sheet?.geometry.dispose(),this.sheet?.material.dispose(),this.looks.dispose();for(let{sheet:{geometry:e,material:t}}of this.covers)e.dispose(),t.dispose();for(let e of[this.borders,this.chosen?.set,this.pointed?.set])e?.dispose()}},w0=({engine:e,inputs:t})=>[new C0(e,t)],T0=(e,t,n,r,i)=>({name:`PADD ${e.slice(1)}  ${t}`,short:`PADD ${e.slice(1)}`,title:`All of PADD ${e.slice(1)}`,at:q(n,r),side:i,isRegion:!0}),E0={P1:T0(`P1`,`East Coast`,-78.2,34.6,`right`),P1A:T0(`P1A`,`New England`,-70.9,44.1,`left`),P1B:T0(`P1B`,`Central Atlantic`,-77.4,41.3,`left`),P1C:T0(`P1C`,`Lower Atlantic`,-82.4,31.2,`right`),P2:T0(`P2`,`Midwest`,-93.3,42.4,`left`),P3:T0(`P3`,`Gulf Coast`,-98.7,31.6,`left`),P4:T0(`P4`,`Rocky Mountain`,-106.5,46.4,`left`),P5:T0(`P5`,`West Coast`,-118.9,43,`left`),CUSHING:{name:`Cushing`,short:`Cushing`,title:`Cushing, Oklahoma`,subtitle:`Delivery point of the WTI contract`,at:q(-96.61,36.255),side:`right`,isRegion:!1,sites:[q(-96.767,35.985)]},SPR:{name:`Strategic Petroleum Reserve`,short:`Reserve`,title:`Strategic Petroleum Reserve`,subtitle:`Four underground sites in Texas and Louisiana`,at:q(-92.75,31.95),side:`right`,isRegion:!1,sites:[q(-95.3771,28.9165),q(-94.2438,29.7496),q(-93.4034,29.9953),q(-91.3082,30.3166)]}},ev=Array.from({length:12},(e,t)=>{let n=t<6?.92:.55,r=(60*t+(t<6?30:0))*Math.PI/180;return[Math.cos(r)*n,Math.sin(r)*n]});function tv(e,[t,n],r,i={z0:0,z1:0}){let a=Er(r)/2,o=e.ground(t,n);i.z0=o.z0,i.z1=o.z1;for(let[r,o]of ev){let{z0:s,z1:c}=e.ground(t+r*a,n+o*a);i.z0=Math.max(i.z0,s),i.z1=Math.max(i.z1,c)}return i}var nv=`#0b0f12`,rv=4,iv=9,av=30,ov=q(-76.5,36.9),sv=-1e3,cv=W.region-50,lv=class{id;kind;read;object=new ga;world;inputs;unhook;signs=[];marks=null;written=[];hovered=null;isStale=!0;seen=``;constructor({engine:e,world:t,inputs:n},r,i,a,o){this.id=r,this.kind=i,this.read=o,this.world=t,this.inputs=n;let s=()=>{this.isStale=!0,e.invalidate()},c=()=>{this.seen=``,e.invalidate()};this.unhook=[...a.map(e=>n.on(e,s)),n.on(`gauges`,c),n.on(`selected`,c),n.on(`pointed`,c),e.on(`hover`,e=>{this.hovered=e?.layer===r?e.id:null,c()})]}build(){this.isStale=!1,this.marks?.object.removeFromParent(),this.marks?.dispose(),this.signs=this.read(this.inputs),this.marks=new pa(this.signs.length,{casing:3,order:30}),this.object.add(this.marks.object),this.seen=``}update(e){let t=e.shown(this.id);if(this.object.visible=t>0,!t)return!1;this.isStale&&this.build();let{scale:n,view:r,mix:i}=e,a=[n.toPrecision(4),Math.round(r.pitch),i.hex>=.5,e.shown(`storage`)>.5].join();return a!==this.seen&&(this.seen=a,this.signs.forEach((t,n)=>{let{at:[r,i],shift:a}=this.placeOf(t,e);this.marks.set(n,{shape:t.shape,x:r,y:i,ground:this.world.ground(r,i),size:t.size,fill:t.fill,outline:t.shape===`storm`?null:nv,width:1.4,shift:a,turn:t.isDown?Math.PI:0,highlight:this.lightOf(t.id)})}),this.write(e)),this.marks.update(e,t)}lightOf(e){let t=t=>t?.kind===this.kind&&t.id===e;return t(this.inputs.get(`selected`))?1:this.hovered===e||t(this.inputs.get(`pointed`))?.6:0}placeOf({at:e,seat:[t,n],size:r},{mix:i,scale:a,view:o,shown:s}){let c=(t-(n-1)/2)*(r+rv);if(Array.isArray(e))return{at:e,shift:[c,0]};let{region:l,side:u}=e,d=i.hex>=.5&&s(`storage`)>.5&&!!this.inputs.get(`gauges`)?.gauges.some(e=>e.id===l),f=E0[l];if(!d&&l===`P1`&&u===`below`&&i.hex>=.5)return{at:ov,shift:[c,0]};if(!d||!f)return{at:i.hex>=.5&&f?f.at:Tp[l].at,shift:[c,u===`above`?av:-30]};let p=Er(a)/2*a,m=o.pitch*Math.PI/180;return{at:f.at,shift:[c,u===`above`?p*(Math.sin(m)*so.rim+Math.cos(m)*so.outer)+iv:-(p*Math.cos(m)+iv)]}}write(e){this.written=this.signs.flatMap(t=>{let{at:[n,r],shift:[,i]}=this.placeOf(t,e),a=t.size/2+2,o=this.lightOf(t.id)>0,[s,c]=t.seat;return t.label?[{id:t.id,kind:`asset`,text:t.label.text,detail:t.label.detail,x:n,y:r,covers:[a,i+a,a-i],priority:t.label.priority,strong:o||void 0}]:s?[]:[{id:t.id,kind:`asset`,text:``,x:n,y:r,lift:i,covers:[c*(t.size+rv)/2,i+a,a-i],priority:cv}]})}labels(){return this.written}hit(e){this.isStale&&this.build();let t=this.signs.find(t=>t.id===e);return t?this.hitOf(t,0):null}hitOf(e,t){let[n,r]=Array.isArray(e.at)?e.at:E0[e.at.region]?.at??Tp[e.at.region].at;return{kind:this.kind,layer:this.id,id:e.id,x:n,y:r,distance:t}}pick(e,t,n){let r=this.marks?.pick(e,t,n),i=r&&this.signs[r.index];return i?this.hitOf(i,r.distance>0?r.distance:sv):null}card({id:e}){return this.signs.find(t=>t.id===e)?.card??null}list({bounds:[e,t,n,r]}){return this.signs.map(e=>({hit:this.hitOf(e,0),name:e.name,size:e.extent,weight:e.weight})).filter(({hit:{x:i,y:a}})=>i>e&&i<n&&a>t&&a<r)}dispose(){for(let e of this.unhook)e();this.marks?.dispose()}},uv=e=>[new lv(e,`weather`,`weather`,[`weather`],e=>{let t=e.get(`weather`);return t?function(e){return gm(e.marks.map((t,n)=>({id:t.id,at:q(t.lon,t.lat),shape:`disc`,size:t.level===`warning`?11:8,fill:dm,label:{text:t.name,detail:`${t.state_name}, ${ym(t.count,`alert`)}`,priority:W.city-n},card:xm(t,e),name:`${t.name}, ${t.state_name}`,extent:ym(t.count,`alert`),weight:100-n})))}(t):[]}),new lv(e,`alerts`,`alert`,[`alerts`,`product`],e=>function(e,t){return gm(e.filter(e=>e.product===t&&nm(e.region)).map((e,t)=>({id:e.id,at:{region:e.region,side:`above`},shape:`triangle`,size:13,fill:e.direction===`low`?e.fading?lm:sm:e.fading?um:cm,isDown:e.direction===`low`,card:function(e){let{value:t,unit:n,data_class:r,ref:i}=e.value,a=[];return e.kind===`combination`?e.score!==null&&a.push({name:`Unusual together`,value:`${g(Math.round(e.score))} percentile of earlier weeks`}):(a.push({name:`Figure`,value:v(t,n)}),e.normal!==null&&a.push({name:`Normal`,value:v(e.normal,n),detail:e.compared_with??void 0}),e.normal!==null&&t!==null&&a.push({name:`Difference`,value:`${O(t-e.normal,n)} ${n}`})),a.push({name:`On since`,value:`week to ${p(e.start)}`}),{title:Sm(e),subtitle:hm(e.region),evidence:e.kind===`combination`?`estimated`:am(r),rows:a,note:e.headline,period:`Week to ${p(e.at)}`,source:`EIA. BARREL raises the alert by a fixed rule`,ref:i??void 0,action:`Open this alert`}}(e),name:`${Sm(e)}, ${Tp[e.region].name}`,extent:(e=>e===1?`first week`:`${e} weeks`)(e.weeks),weight:500-t})))}(e.get(`alerts`)??[],e.get(`product`))),new lv(e,`events`,`event`,[`events`],e=>{let t=e.get(`events`);return t?vm(t):[]})],dv=new R,fv=new R,pv={color:Z.water,width:1.5,opacity:0},mv={still:!0},hv={coarse:4},gv={coarse:2,sinks:!0},_v=class{courses;looks;set;still;look=``;lift=``;constructor(e,t,{still:n=!1,...r}){this.courses=e,this.looks=t,this.still=n,this.set=new mr(e.map(({points:e},t)=>({id:String(t),points:e,color:`#000`,width:1})),r)}update(e,t,n,r){let{mix:i}=e,a=i.terminal+i.flows,o=[i.hex,i.fundamentals].map(e=>Math.round(e*50)).join(),s=`${o},${this.still?0:n.version}`;if(s!==this.look){let e=!this.look.startsWith(`${o},`),t=this.blend(a,i.hex,i.fundamentals);this.look=s,this.courses.forEach(({sides:r},i)=>{!this.still&&r&&r[0]!==r[1]?this.set.style(String(i),this.marked(t,r,n)):e&&this.set.style(String(i),t.look)})}i.fundamentals>0&&this.looks.plates&&this.raise(r),this.set.bias=3+8*i.hex,this.set.update(e,t)}dispose(){this.set.dispose()}blend(e,t,n){let r=[[this.looks.flat,e],[this.looks.hex,t],[this.looks.plates,n]].filter(([e,t])=>e&&t>0),i=r.reduce((e,[,t])=>e+t,0);if(!i)return{look:{color:`#000`,width:1,opacity:0},there:0};let a=e=>r.reduce((t,[n,r])=>t+e(n)*r/i,0);dv.setRGB(0,0,0);for(let[e,t]of r)dv.add(fv.set(e.color).multiplyScalar(t/i));return{look:{color:`#${dv.getHexString()}`,width:a(e=>e.width),opacity:a(e=>e.opacity)*i,casing:a(e=>e.casing??0)},there:i}}marked({look:e,there:t},n,r){let i=t>0?r.on(n):null;if(!i)return{...e,evidence:`observed`};let{strength:a}=i;return{color:e.opacity>0?`#${dv.set(e.color).lerp(fv.set(i.color),a).getHexString()}`:i.color,width:e.width+(1.7-e.width)*a,opacity:e.opacity+(t-e.opacity)*a,casing:Math.max(e.casing??0,1.5*a),evidence:i.isEstimate?`estimated`:`observed`}}raise(e){let t=[...e.values()].map(e=>e.toPrecision(4)).join();t!==this.lift&&(this.lift=t,this.courses.forEach(({sides:t},n)=>{t&&this.set.style(String(n),{plate:Math.max(...t.map(t=>t?e.get(t)??0:0))})}))}},vv=`base/shores.bin`,yv=0x524f4853,bv=4,xv=3.6,Sv=3.3,Cv=1.8,wv=.25,Tv=40,Ev=`rivers`,ey=Object.keys(wo).indexOf(Ev),ty=class{places=new Map;steps;data;constructor(e){let[t,n,r,i,a]=new Uint32Array(e,0,5);if(t!==yv||n!==bv||r!==160)throw Error(`The file with the fine shores has another form than this map expects.`);let o=new Uint32Array(e,20,a*4);this.steps=i,this.data=new Uint16Array(e,20+a*16);for(let e=0;e<o.length;e+=4)this.places.set(o[e+1]*wr+o[e],o[e+2])}has(e){return this.places.has(e)}read(e){let{data:t,steps:n}=this,r=G.x0+e%wr*160,i=G.y0+Math.floor(e/wr)*160,a=[],o=[],s=[],c=this.places.get(e),l=()=>{let e=[],a=[],o=[],s=160*n/2,l=s;for(let u=t[c++];u>0;u--){let u=t[c++],d=t[c++];s+=ny(u>>1),l+=ny(d>>1),e.push([r+s/n,i+l/n]),a.push((u&1)==1&&!(d&1)),o.push((d&1)==1)}return{points:e,isCoast:a,isBank:o}};for(let e=t[c++];e>0;e--){let e=t[c++],n=[];for(let r=t[c++];r>0;r--){let{points:t,isCoast:r,isBank:i}=l();t.push(t[0]),n.push(t);for(let n of ry(t,r))o.push({points:n,sides:[wp[e-1],null]});for(let e of ry(t,i))o.push({points:e})}a.push({tag:e+10,polygons:[n]})}for(let e=t[c++];e>0;e--)s.push({rank:t[c++],points:l().points});return{land:a,shores:o,rivers:s}}},ny=e=>e>>1^-(e&1);function ry(e,t){let n=t.length,r=t.indexOf(!1);if(r<0)return[e];let i=[],a=[];for(let o=1;o<=n;o++){let s=(r+o)%n;t[s]?(a.length||a.push(e[s]),a.push(e[s+1])):(a.length&&i.push(a),a=[])}return i}var iy=class{engine;object=new ga;streams=new ga;file=null;isAsked=!1;isNear=!1;areas=[];squares=new Map;round=0;constructor(e){this.engine=e,this.streams.renderOrder=ey,this.object.add(this.streams)}under(e){this.areas.push(e)}update(e,t,n){this.isNear=t>0&&e.scale>(this.isNear?Sv:xv);let r=+!!this.isNear;if(t>0&&e.scale>Cv&&this.fetch(),!this.file||r===0&&!this.squares.size)return!1;this.round++,this.object.renderOrder=this.object.parent?.renderOrder??0;let i=e.animate?e.dt/wv:1,a=!1,o=!1;if(r>0)for(let t of oy(e)){let n=this.squares.get(t);n?n.used=this.round:this.file.has(t)&&(!o&&!e.moving&&(this.squares.set(t,this.build(t)),o=!0),a=!0)}for(let[o,s]of this.squares){let c=s.used===this.round?r:0;s.share!==c&&(s.share=Math.abs(c-s.share)<=i?c:s.share+Math.sign(c-s.share)*i,a||=s.share!==c,dr[o]=Math.round(s.share*255),ya.needsUpdate=!0);for(let e of s.meshes)e.visible=s.share>0;s.edges.update(e,t*s.share,n,ay),s.rivers.update(e,t*e.shown(Ev)*s.share),s.share===0&&s.used!==this.round&&this.squares.size>Tv&&this.drop(o,s)}return a&&!e.animate&&this.engine.invalidate(),a}dispose(){for(let[e,t]of this.squares)this.drop(e,t)}fetch(){this.isAsked||(this.isAsked=!0,us(vv).then(async e=>{e.ok&&(this.file=new ty(await e.arrayBuffer()),this.engine.invalidate())}).catch(()=>void 0))}build(e){let{land:t,shores:n,rivers:r}=this.file.read(e),i=p_(r0(t)),a=this.areas.map(e=>{let t=new hn(i,e.material);return t.frustumCulled=!1,t.renderOrder=e.renderOrder+.1,e.add(t),t}),o=new _v(n,{flat:{color:Z.coast,width:1.1,opacity:1},hex:null,plates:null},{order:6}),s=new mr(r.map(({rank:e,points:t},n)=>({id:String(n),points:t,color:Eo.river,width:1.3-.05*e})));return this.object.add(o.set.object),this.streams.add(s.object),{shape:i,meshes:a,edges:o,rivers:s,share:0,used:this.round}}drop(e,{shape:t,meshes:n,edges:r,rivers:i}){this.squares.delete(e);for(let e of n)e.removeFromParent();t.dispose();for(let e of[r.set,i])e.object.removeFromParent(),e.dispose();dr[e]=0,ya.needsUpdate=!0}},ay=new Map;function oy({camera:e}){let[t,n,r,i]=e.bounds(4),a=[],o=e=>Math.floor((e-G.x0)/160),s=e=>Math.floor((e-G.y0)/160);for(let e=Math.max(s(n),0);e<=Math.min(s(i),la-1);e++)for(let n=Math.max(o(t),0);n<=Math.min(o(r),wr-1);n++)a.push(e*wr+n);return a}var sy=class e{engine;world;states;seams;shores;pending=null;constructor(e,t,n){this.engine=e,this.world=t,this.states=n,this.shores=new iy(e);let r=o0(n,(e,t)=>t===null?null:[n[e].region,n[t].region].sort().join(` `));this.seams=[...r].flatMap(([e,t])=>{let n=e.split(` `),[r,i]=n,a=r===i?`state`:r.slice(0,2)===i.slice(0,2)?`part`:`region`;return t.map(e=>({kind:a,points:e,sides:n}))})}static async open(t,n){return new e(t,n,await x1())}rest(){return this.pending??=(async()=>{(function(e){new on().load(ls(`hex/relief.webp`),t=>{t.format=yr,t.colorSpace=``,t.magFilter=ca,t.anisotropy=4,u_.value=t,e()},void 0,()=>void 0)})(()=>this.engine.invalidate());let[e,t,n]=await Promise.all([e0(),t0(),n0()]),r=[...e,...t],i=this.states.length,a=[...this.states,...r],o=e=>e<i?`US`:r[e-i].code.slice(0,2),s=e=>this.states[e].region,c=o0(a,(e,t)=>{if(t===null)return e<i?`coast ${s(e)}`:`far`;let n=o(e);return n===o(t)?n===`US`?null:`province`:`country ${e<i?s(e):t<i?s(t):``}`}),l=(e=[])=>e.map(ly).flat(),u=e=>[...c].filter(([t])=>t.startsWith(e)).flatMap(([e,t])=>{let n=e.split(` `)[1];return l(t).map(e=>({points:e,sides:n?[n,null]:void 0}))});return{neighbours:r,lakes:n,coasts:u(`coast`),farCoasts:l(c.get(`far`)),countryLines:u(`country`),provinceLines:l(c.get(`province`))}})()}whenCalm(e){let t=()=>setTimeout(()=>cy(e),2500);this.engine.isReady?t():this.engine.on(`ready`,t)}waiting=[];prepare(e){if(this.waiting.push(e),this.waiting.length>1)return;let t=()=>{this.waiting[0].prepare()||this.waiting.shift(),this.waiting.length&&cy(t)};this.whenCalm(t)}},cy=e=>{`requestIdleCallback`in window?requestIdleCallback(e,{timeout:3e3}):setTimeout(e,50)};function ly(e){let t=[],n=[];for(let r=1;r<e.length;r++){let i=e[r-1],a=e[r];dy(i,a)?(n.length>1&&t.push(n),n=[]):(n.length||n.push(i),n.push(a))}return n.length>1&&t.push(n),t}var uy={x:[-4200,4200,-3060,-2280],y:[-1500,4700,250,870]},dy=(e,t)=>e[0]===t[0]&&uy.x.includes(e[0])||e[1]===t[1]&&uy.y.includes(e[1]),fy={frame:{flat:{color:Z.state,width:1,opacity:1},hex:{color:`#aebbc4`,width:1,opacity:.16},plates:{color:`#aebbc4`,width:1,opacity:.16}},state:{flat:{color:Z.state,width:1,opacity:1},hex:{color:`#aebbc4`,width:1,opacity:.17},plates:{color:Z.water,width:1,opacity:.3}},part:{flat:{color:Z.region,width:1,opacity:.6},hex:{color:`#d3dce1`,width:1,opacity:.26},plates:null},region:{flat:{color:Z.region,width:1.5,opacity:1},hex:{color:`#d3dce1`,width:1.4,opacity:.46,casing:1.6},plates:null},country:{flat:{color:Z.country,width:1.1,opacity:1},hex:{color:`#c3ccd2`,width:1.1,opacity:.3},plates:null},abroad:{flat:{color:Z.country,width:1.1,opacity:1},hex:null,plates:null},platePart:{flat:null,hex:null,plates:{color:Z.water,width:1.3,opacity:.8}},plateRegion:{flat:null,hex:null,plates:{color:Z.water,width:2.2,opacity:1}},plateAbroad:{flat:null,hex:null,plates:pv},hexCoast:{flat:null,hex:pv,plates:pv},outline:{flat:pv,hex:pv,plates:null},link:{flat:null,hex:pv,plates:null}},py={state:`stateLines`,part:`regionLines`,region:`regionLines`,platePart:`regionLines`,plateRegion:`regionLines`},my=({sides:e})=>e?.[0].slice(0,2)===e?.[1]?.slice(0,2),hy=()=>new Promise(e=>setTimeout(e));async function gy(){let e=await h1(`us_counties.geojson`),t=new Map;for(let n of e)t.set(n.properties.state,[...t.get(n.properties.state)??[],n]);let n=[];for(let e of t.values()){let t=e.map(({geometry:{type:e,coordinates:t}})=>({polygons:(e===`Polygon`?[t]:t).map(e=>e.map(e=>v1(e)))}));n.push(...o0(t,(e,t)=>t===null?null:`county`).get(`county`)??[]),await hy()}return new mr(n.map((e,t)=>({id:String(t),points:e,color:Z.county,width:1})),{order:-1})}var _y=12,vy=e=>Math.min(1,Math.log2(1+Math.max(e,0)/12)/8.4);function yy({coarse:e}){let t=Math.ceil((G.x1-G.x0)/_y),n=Math.ceil((G.y1-G.y0)/_y),r=new Float32Array(t*n);for(let i=0;i<n;i++)for(let n=0;n<t;n++){let a=e.at(G.x0+(n+.5)*_y,G.y0+(i+.5)*_y);r[i*t+n]=a<0?1:vy(e.isWater(a)?-e.elev[a]:0)}for(let e=0;e<3;e++)r=by(by(r,t,n,1,t),n,t,t,1);let i=new wa(Uint8Array.from(r,e=>Math.round(e*255)),t,n,yr,no);return i.minFilter=i.magFilter=ca,i.unpackAlignment=1,i.needsUpdate=!0,i}function by(e,t,n,r,i){let a=new Float32Array(e.length);for(let o=0;o<n;o++)for(let n=0;n<t;n++){let s=0;for(let a=-2;a<=2;a++)s+=e[o*i+Math.min(t-1,Math.max(0,n+a))*r];a[o*i+n*r]=s/5}return a}var xy=`
uniform vec3 uHome, uAbroad;
void main() {
  // The hills are a whisper: they place a refinery in its landscape and never compete with a figure.
  gl_FragColor = vec4((vTag > 0.5 ? uHome : uAbroad) * (1.0 + hill() * (vTag > 0.5 ? 1.5 : 0.8)), uShown * afloat(vWorld) * handover());
  #include <colorspace_fragment>
}`,Sy=`
uniform vec3 uDeep, uShallow;
uniform sampler2D uDepths;
void main() {
  // The sea floor in two quiet tones: the shelf, where the platforms stand, and the deep beyond it.
  float deep = smoothstep(0.12, 0.66, texture(uDepths, onPlane()).r);
  // Beyond the plane no depth is known. The floor falls away there, or the last tone would run on as a pale band.
  deep = mix(1.0, deep, smoothstep(-350.0, 0.0, insidePlane(vWorld)));
  gl_FragColor = vec4(mix(uShallow, uDeep, deep), uShown);
  #include <colorspace_fragment>
  gl_FragColor.rgb += (hash2(gl_FragCoord.xy) - 0.5) / 255.0; // So few dark tones would show as steps.
}`,Cy=`
uniform vec3 uInk;
void main() {
  // The tag is the scale from which this lake is large enough to see.
  // Fine land has all its lakes cut out, so there this shape steps back.
  gl_FragColor = vec4(uInk, uShown * smoothstep(0.87, 1.15, uScale / vTag) * (1.0 - takenOver()));
  #include <colorspace_fragment>
}`,wy=new Map,Ty=26,Ey=60;function e2({box:e,label:t},{world:n}){let r=Math.max(e[2]-e[0],e[3]-e[1]);return(n.regionAt(...t)===null?Ey:Ty)/Math.max(r,.5)}var t2=.14,n2=[`chosen`,`lit`,`warned`],r2=class{chosen=null;lit=null;warned=[];version=0;lights=new Map;get isOn(){return this.lights.size>0}step(e){for(let e of[this.chosen,this.lit,...this.warned])e&&!this.lights.has(e)&&this.lights.set(e,{chosen:0,lit:0,warned:0});let t=e.animate?e.dt/t2:1,n=!1;for(let[e,r]of this.lights){for(let i of n2){let a=(i===`warned`?this.warned.includes(e):e===this[i])?1:0,o=r[i];o!==a&&(r[i]=Math.abs(a-o)<=t?a:o+Math.sign(a-o)*t,this.version++,n||=r[i]!==a)}r.chosen||r.lit||r.warned||this.lights.delete(e)}return n}on([e,t]){let n=0,r=0,i=0;for(let[a,o]of this.lights)em(e,a)!==(t!==null&&em(t,a))&&(n=Math.max(n,o.chosen),r=Math.max(r,o.lit),i=Math.max(i,o.warned));return n>0?{strength:n,color:Z.chosen,isEstimate:!1}:i>0?{strength:i*(.72+.28*r),color:Z.warned,isEstimate:!0}:r>0?{strength:r*.8,color:Z.lit,isEstimate:!1}:null}},i2=.2,a2=24,o2=4;function s2(e){let t=Math.min(1,Math.max(0,Math.log2(e/1.15)/1.7));return .8*t*t*(3-2*t)}var c2=new R(Z.blank),l2=`
uniform vec4 uTint[8]; // Colour of each region, and 1 when it has a reading.
uniform vec3 uHatch, uGround;
uniform float uBack;
void main() {
  vec4 tint = uTint[int(tagOf() + 0.5)];
  // No data: thin slanted lines, fixed to the ground. Their spacing doubles as the map zooms, so they stay even.
  float each = 8.0 / exp2(floor(log2(uScale) + 0.5)), at = (vWorld.x + vWorld.y) * 0.70711 / each;
  float width = max(fwidth(at), 1e-5), line = 1.0 - smoothstep(0.2, 1.1, abs(fract(at) - 0.5) / width);
  gl_FragColor = mix(vec4(uHatch, line), vec4(mix(tint.rgb, uGround, uBack) * (1.0 + hill() * 0.4), 1.0), tint.a);
  gl_FragColor.a *= uShown * handover();
  #include <colorspace_fragment>
}`,u2=class{atlas;id=`measure`;object=new ga;heights=new Map(wp.map(e=>[e,0]));tints=Array.from({length:8},()=>new pt(0,0,0,0));goals=Array.from({length:8},()=>new pt(0,0,0,0));flat;raised;measure=null;usual=[];written=[];room=`far`;strength=0;plated=``;constructor(e){this.atlas=e;let t=r0(e.states.map(({polygons:e,region:t})=>({polygons:e,tag:wp.indexOf(t)+1}))),n={uTint:{value:this.tints},uHatch:{value:new R(Z.hatch)},uGround:{value:new R(Z.land)},uBack:{value:0}};this.flat=f_(t,l2,n,3.5);let r=new ga;r.renderOrder=Object.keys(wo).indexOf(`flatland`),r.add(this.flat),e.shores.under(this.flat),this.raised=f_(t,l2.replace(`tint.a);`,`tint.a); if (tint.a > 0.0) discard;`).replace(` * handover()`,``),n),this.object.add(r,this.raised)}set(e){this.measure=e,this.plated=``,wp.forEach((e,t)=>{let n=d2(this.measure,e),r=this.goals[t+1],i=this.tints[t+1];if(!n){r.w=0;return}let{r:a,g:o,b:s}=new R(n.color);r.set(a,o,s,1),i.w===0&&i.set(a,o,s,0)}),this.written=this.usual=f2(e,this.room),this.atlas.engine.invalidate()}isWritten({mix:e,shown:t}){return this.measure!==null&&t(this.id)*(e.terminal+e.fundamentals)>.35}follow(e){if(e.moving||!this.written.length)return;let{camera:t}=e,{padding:n,width:r,height:i}=t,a=n.left+90,o=n.top+40,s=r-n.right-90,c=i-n.bottom-40,l=(e,n)=>{let r=t.screenOf(e,n,0);return r.depth>0&&r.x>a&&r.x<s&&r.y>o&&r.y<c},u=this.written.filter((e,t)=>!l(e.x,e.y)||((e,t)=>e!==t&&t.leader!==void 0&&l(t.x,t.y))(e,this.usual[t]));if(!u.length||s<=a||c<=o)return;let d=new Map;for(let e=0;e<=12;e++)for(let n=0;n<=8;n++){let r=t.groundAt(a+(s-a)*e/12,o+(c-o)*n/8,0),i=r&&this.atlas.world.regionAt(...r);i&&d.set(i,[...d.get(i)??[],r])}let f=!1;this.written=this.written.map((e,t)=>{if(!u.includes(e))return e;let n=this.usual[t],r=tm(n.id.split(` `)[0]).flatMap(e=>d.get(e)??[]),i=[0,1].map(e=>r.reduce((t,n)=>t+n[e],0)/r.length),a=l(n.x,n.y)||r.length<8,[o,s]=a?[n.x,n.y]:r.reduce((e,t)=>Math.hypot(t[0]-i[0],t[1]-i[1])<Math.hypot(e[0]-i[0],e[1]-i[1])?t:e);return o===e.x&&s===e.y?e:(f=!0,a?n:{...e,id:`${n.id} ${Math.round(o)} ${Math.round(s)}`,x:o,y:s,leader:void 0})}),f&&this.atlas.engine.invalidate()}isNeeded({mix:e}){return e.fundamentals>0}update(e){let t=+!!this.measure,n=e.animate?e.dt/i2:1,{terminal:r,fundamentals:i}=e.mix,a=+(e.shown(this.id)>0);this.strength=Math.abs(t-this.strength)<=n?t:this.strength+Math.sign(t-this.strength)*n;let o=this.strength!==t;this.tints.forEach((e,t)=>{let r=this.goals[t],i=Math.max(Math.abs(r.x-e.x),Math.abs(r.y-e.y),Math.abs(r.z-e.z),Math.abs(r.w-e.w));i!==0&&(i<.004||n>=1?e.copy(r):(e.lerp(r,Math.min(1,n*1.6)),o=!0))}),this.flat.visible=r>0&&this.strength>0,this.flat.material.uniforms.uShown.value=r*a*this.strength,this.flat.material.uniforms.uBack.value=s2(e.scale),this.raised.visible=i>0&&this.strength>0,this.raised.material.uniforms.uShown.value=i*a*this.strength,i>0&&this.raise(e);let s=function(e,t){return e<.17*(t===`tight`?1.04:.96)?`tight`:e<.5*(t===`near`?.96:1.04)?`far`:`near`}(e.scale,this.room);return s!==this.room&&(this.room=s,this.written=this.usual=f2(this.measure,s)),this.isWritten(e)&&this.follow(e),o}raise(e){let t=this.atlas.engine.get(`tiles`);if(!t)return;let n=e.shown(this.id)>0?this.measure:null,r=Math.round(Math.log2(e.scale)*24),i=a2/2**(r/24),a=o2/2**(r/24),o=`${r} ${n!==null}`;if(o!==this.plated){this.plated=o;let e=new Map,s=s2(2**(r/24));for(let t of wp){let r=d2(n,t);e.set(t,{color:p2(new R(r?.color??Z.blank).lerp(c2,s)),height:r?i:a})}t.setPlates(e)}let s=e.mix.hex===0;for(let r of wp){let{at:[o,c]}=Tp[r];this.heights.set(r,s?t.heightAt(o,c,e)/Math.max(U.uRelief.value,.001):d2(n,r)?i:a)}this.raised.material.uniforms.uLift.value=s?Math.min(...this.heights.values()):a}labels(e){return this.isWritten(e)?this.written:[]}dispose(){for(let{geometry:e,material:t}of[this.flat,this.raised])e.dispose(),t.dispose()}};function d2(e,t){return e?.regions[t]??(t.length>2?e?.regions[t.slice(0,2)]:void 0)}function f2(e,t){if(!e)return[];let{regions:n}=e,r=(e,n,r)=>{let{name:i,at:a,aside:o}=Tp[e],s=o!==void 0&&t!==`near`,[c,l]=s?o:a,u=t===`tight`;return{id:`${e} ${t}`,kind:r?`value`:`note`,text:`${Ep(e)}  ${u?``:i}
${n}`,detail:u?void 0:r?.detail,mark:r?.color,chip:!0,x:c,y:l,leader:s?a:void 0,priority:W.value}},i=Object.keys(n).filter(nm),a=wp.filter(t=>!d2(e,t)),o=tm(`P1`),s=o.every(e=>a.includes(e))?[`P1`,...a.filter(e=>!o.includes(e))]:a;return[...i.map(e=>r(e,n[e].text,n[e])),...s.map(e=>r(e,`no data`))]}function p2(e){let{uSun:t,uSunColor:n,uSkyColor:r}=U,i=t.value.z;return e.r/=n.value.r*i+r.value.r,e.g/=n.value.g*i+r.value.g,e.b/=n.value.b*i+r.value.b,`#${e.getHexString()}`}var m2=e=>e.split(`,`).map(e=>e.trim().replace(/\s+/g,` `)),h2=m2(`Houston TX, New York NY, Chicago IL, Los Angeles CA, San Francisco CA, New Orleans LA, Cushing OK, Seattle WA`),g2=m2(`Boston MA, Philadelphia PA, Corpus Christi TX, Port Arthur TX, Lake Charles LA, Baton Rouge LA, Dallas TX, Atlanta GA, Miami FL, Detroit MI,
  Minneapolis MN, St. Louis MO, Kansas City MO, Salt Lake City UT, Portland OR, San Diego CA, Phoenix AZ, Tulsa OK, Oklahoma City OK, Washington DC,
  Tampa FL, Pittsburgh PA, Memphis TN, Honolulu HI, Anchorage AK, Billings MT, El Paso TX, San Antonio TX, Midland TX, Denver CO, Buffalo NY, Cleveland OH,
  Norfolk VA, Charleston SC, Savannah GA, Jacksonville FL, Mobile AL, Albuquerque NM, Las Vegas NV, Bakersfield CA, Boise ID, Spokane WA, Omaha NE,
  Toledo OH, Nashville TN, Charlotte NC, Portland ME, Bismarck ND, Casper WY, Louisville KY, Edmonton Alberta, Calgary Alberta, Toronto Ontario,
  Montréal Québec, Vancouver British Columbia, Monterrey Nuevo León`),_2=m2(`Newark NJ, Perth Amboy NJ, Linden NJ, Beaumont TX, Pasadena TX, Baytown TX, Galveston TX, Wilmington DE, Baltimore MD, Long Beach CA, Richmond CA,
  Tacoma WA, Bellingham WA, Joliet IL, Lima OH, Canton OH, Evansville IN, Tyler TX, Victoria TX, Greensboro NC, Spartanburg SC, New Haven CT, Providence RI, Albany NY,
  Cheyenne WY, Great Falls MT, Farmington NM, Odessa TX, Tuscaloosa AL, Houma LA, Fort Lauderdale FL`),v2=[[`Pacific Ocean`,-129.2,41.2,0,2.2],[`Atlantic Ocean`,-74.6,32.2,0,2.2],[`Gulf of Mexico`,-93,23.9,0,.7,`Gulf of America in EIA reports`],[`Gulf of Mexico`,-93.7,27.3,.7,4,`Gulf of America in EIA reports`],[`Gulf of California`,-111.2,27.4,.35,3],[`Gulf of Maine`,-68.4,43.1,.9,6],[`Straits of Florida`,-80.9,24.1,.7,6],[`Gulf of St. Lawrence`,-62.2,48.1,.35,3],[`Gulf of Alaska`,-146.5,58.2,.5,6],[`Bering Sea`,-168.6,58.2,.7,6],[`Beaufort Sea`,-146,71.2,2,8],[`Cook Inlet`,-152.1,59.95,2.6,30],[`Prince William Sound`,-147.2,60.45,3,30],[`Chesapeake Bay`,-76.2,37.9,1.6,14],[`Delaware Bay`,-75.15,39.1,2.2,20],[`Long Island Sound`,-72.9,41.1,2.2,20],[`Cape Cod Bay`,-70.3,41.88,3,20],[`Galveston Bay`,-94.83,29.5,3,40],[`Matagorda Bay`,-96.2,28.55,4,30],[`Mobile Bay`,-88,30.45,3.4,30],[`Lake Pontchartrain`,-90.1,30.19,2.2,30],[`Corpus Christi Bay`,-97.28,27.78,5,42],[`Houston Ship Channel`,-95.126,29.734,6,42],[`Puget Sound`,-122.45,47.72,3,30],[`Strait of Juan de Fuca`,-123.9,48.25,2.2,24],[`San Francisco Bay`,-122.28,37.68,5,40],[`San Pablo Bay`,-122.4,38.06,9,42],[`Upper New York Bay`,-74.045,40.665,9,42],[`Newark Bay`,-74.129,40.681,12,42],[`Arthur Kill`,-74.2,40.607,9,42],[`Raritan Bay`,-74.16,40.475,7,42],[`Sabine Lake`,-93.854,29.86,6,42],[`Santa Barbara Channel`,-119.8,34.23,2.6,24],[`Tampa Bay`,-82.6,27.72,3.4,30],[`Lower New York Bay`,-74.04,40.53,7,42],[`Kill Van Kull`,-74.105,40.646,14,42],[`East River`,-73.968,40.732,13,42],[`Boston Harbor`,-70.944,42.314,8,42],[`Narragansett Bay`,-71.35,41.6,5,40],[`Hampton Roads`,-76.34,36.97,6,42],[`Trinity Bay`,-94.75,29.68,5,42],[`San Pedro Bay`,-118.16,33.71,8,42],[`Carquinez Strait`,-122.179,38.056,9,42],[`Suisun Bay`,-122.055,38.067,9,42],[`Calcasieu Lake`,-93.29,29.93,5,42],[`Neches River`,-94.008,30.022,10,42],[`Lake Borgne`,-89.63,30.04,5,40],[`Barataria Bay`,-89.93,29.36,5,40],[`Mississippi Sound`,-88.8,30.27,3.6,30],[`Saginaw Bay`,-83.45,43.85,2.4,20],[`Green Bay`,-87.75,44.85,2.4,20]];async function y2(e,t){let n=wp.map(e=>{let{name:t,at:[n,r]}=Tp[e];return{id:e,kind:`region`,text:`${Ep(e)}
${t}`,x:n,y:r,priority:W.region,to:1.3}}),r=[...e.states.flatMap(C2),...v2.map(([e,t,n,r,i,a])=>{let[o,s]=q(t,n),c=r<.3||a!==void 0;return{id:`${e} ${r}`,kind:`water`,text:e,detail:a,x:o,y:s,from:r,to:i,spread:e.endsWith(`Ocean`)?1:c?.6:0,priority:W.water+(c?80:0)}}),...mi.map(({id:e,rect:[t,n,r],scale:i})=>({id:`inset ${e}`,kind:`note`,text:`${e===`AK`?`Alaska`:`Hawaii`} at ${Math.round(i*100)}% scale`,x:t+.57*(r-t),y:n,priority:W.region,to:2.4})),x2(`Canada`,-106.5,52.6),x2(`Mexico`,-103.6,24.2),x2(`Cuba`,-78.7,21.6),...await T2()],i=[],a=[],o=new Map,s=async()=>{let[t,n]=await Promise.all([e.rest(),h1(`rivers.geojson`)]);i=t.lakes.filter(({name:e,rank:t,great:n})=>e&&(n||t<4)).map(w2),a=function(e){let t=new Map;for(let n of[...e].sort((e,t)=>t.priority-e.priority)){let{text:e,x:r,y:i,from:a=0,to:o=1/0}=n,s=t.get(e)??[];t.set(e,s),s.some(e=>e.from<o&&e.to>a&&Math.hypot(e.x-r,e.y-i)*Math.max(e.from,a)<t4)||s.push(n)}return[...t.values()].flat()}(n.flatMap(({properties:{name:t,rank:n},geometry:r})=>t?_1({properties:null,geometry:r}).flatMap(e=>function(e){let t=[[]];return e.forEach((n,r)=>{r&&Math.hypot(n[0]-e[r-1][0],n[1]-e[r-1][1])>150&&t.push([]),t.at(-1).push(n)}),t.filter(e=>e.length>1)}(v1(e))).flatMap(r=>function(e,t,n,r){let i=/river|fork|branch|bayou|creek|\br\.|^r[ií]o\b/i.test(t)?t:`${t} River`,a=i.length*7.2+14,o=[0];for(let t=1;t<e.length;t++)o.push(o[t-1]+Math.hypot(e[t][0]-e[t-1][0],e[t][1]-e[t-1][1]));let s=o.at(-1),c=[],l=E2[Math.min(n,9)],u=t=>{let n=1;for(;n<o.length-1&&o[n]<t;)n++;let r=e[n-1],i=e[n],a=(t-o[n-1])/Math.max(o[n]-o[n-1],1e-6);return[r[0]+(i[0]-r[0])*a,r[1]+(i[1]-r[1])*a]};for(let e=0;s/2**e>70;e++)for(let o=0;o<2**e;o++){let d=s*(2*o+1)/2**(e+1),[f,p]=u(d);if(r.regionAt(f,p))for(let r=l*2**e;r<24;r*=2){let l=a/r/2;if(d<l||d+l>s)continue;let m=u(d-l),h=u(d+l),g=h[0]-m[0],_=h[1]-m[1],v=Math.hypot(g,_);if(v<l*1.6)continue;let y=0;for(let e=1;e<12;e++){let t=u(d-l+l*e/6);y=Math.max(y,Math.abs((t[0]-m[0])*_-(t[1]-m[1])*g)/v)}y*r>e4||c.push({id:`river ${t} ${e} ${o} ${r.toFixed(2)}`,kind:`water`,text:i,x:f,y:p,along:Math.atan2(_,g)*180/Math.PI,lift:5,from:r,to:r*2,priority:W.minor+80-n*4-e})}}return c}(r,t,n,e.world)):[])),o.clear(),e.engine.invalidate()};return e.whenCalm(()=>void s()),{id:`names`,update(){},dispose(){},labels(s){let c=!!e.engine.get(`areas`)?.isWritten(s),l=c||t.isWritten(s)||e.engine.get(`storage`)?.isWritten(s)?wp:e.engine.get(`scenario`)?.names(s)??[],u=s.shown(`rivers`)>.35&&e.engine.get(`rivers`)!==void 0,d=[`stateNames`,`cityNames`,`waterNames`].filter(e=>!s.shown(e)||c&&e===`stateNames`),f=e.engine.get(`areas`)?.covered()??``,p=`${l},${u},${d},${f}`;return o.has(p)||o.set(p,[...n.filter(({id:e})=>!l.includes(e)),...[...r,...i,...u?a:[]].filter(e=>!d.includes(b2(e))&&!f.split(`,`).includes(e.id))]),o.get(p)}}}var b2=({id:e,kind:t})=>t===`city`?`cityNames`:t===`water`?`waterNames`:e.startsWith(`state `)?`stateNames`:null,x2=(e,t,n)=>{let[r,i]=mn(t,n);return{id:`country ${e}`,kind:`state`,text:e,x:r,y:i,spread:.7,priority:W.state+60,to:1.4}},S2=[{spread:0,letter:9.5,from:K.stateNames},{spread:.5,letter:12.2,from:.62},{spread:1,letter:16.2,from:1}];function C2({code:e,name:t,label:[n,r],box:i,polygons:a}){let o=Math.min(i[2]-i[0],1.6*(i[3]-i[1])),s=a0({polygons:a},n,r),c=t.length*S2[0].letter*.95/o,l=S2.map(({letter:e,from:n},r)=>Math.max(n,c,r?t.length*e/(.55*o):0));return S2.flatMap(({spread:i},a)=>{let c=l[a],u=Math.min(l[a+1]??5,5);return c<u?[{id:`state ${e} ${a}`,kind:`state`,text:t,x:n,y:r,spread:i,from:c,to:u,reach:s,priority:W.state+Math.min(o/40,30)}]:[]})}var w2=({name:e,rank:t,great:n,label:[r,i]})=>({id:`lake ${e}`,kind:`water`,text:e,x:r,y:i,from:n?t?2.2:.3:.9*1.5**(t-1),to:12,priority:W.water+40-t*10});async function T2(){return(await h1(`cities.geojson`)).map(({properties:{name:e,state:t,population:n,min_zoom:r},geometry:i})=>{let[a,o]=i.coordinates,[s,c]=q(a,o),l=`${e} ${t}`,u=h2.includes(l),d=g2.includes(l),f=_2.includes(l),p=.0162*2**(r+1);return{id:l,kind:`city`,text:e,x:s,y:c,from:u?0:d?.42:f?Math.min(Math.max(p,1.1),2.6):Math.max(p,r>6.5&&n<5e4?9:1.5),priority:(u?W.city+60:d?W.city:f?W.minor+60:W.minor)+Math.min(39,Math.log2(Math.max(n,1e3)/1e3)*3)}})}var E2=[0,.5,.5,.6,.6,.75,.95,1.3,2.2,3],e4=6,t4=420,n4=9e3,r4=50,i4=class{atlas;marks;id=`regions`;hovered=null;pointed=null;lifted=null;unhook;constructor(e,t){this.atlas=e,this.marks=t,this.unhook=e.engine.on(`hover`,t=>{this.hovered=t?.kind===`region`&&nm(t.id)?t.id:null,e.engine.invalidate()})}select(e){this.marks.chosen=e&&nm(e)?e:null,this.atlas.engine.invalidate()}point(e){this.pointed=e&&nm(e)?e:null,this.atlas.engine.invalidate()}warn(e){let{marks:t}=this,n=e.filter(nm);n.join()!==t.warned.join()&&(t.warned=n,this.atlas.engine.invalidate())}regionAt(e,t){return((e,t,n)=>e.find(e=>i0(e,t,n))??null)(this.atlas.states,e,t)?.region||null}pick(e,t,n){if(n.mix.fundamentals>.5)return null;let r=this.under(e,t,n),i=r&&this.regionAt(...r);return i?{kind:`region`,layer:this.id,id:i,x:r[0],y:r[1],distance:n4}:null}under(e,t,{camera:n,detail:r}){let i=U.uRelief.value;if(i<.02)return n.groundAt(e,t,0);for(let a=r4*i;a>-2;a-=.4){let o=n.groundAt(e,t,a);if(!o)return null;let{z0:s,z1:c}=this.atlas.world.ground(o[0],o[1]);if((s+(c-s)*r)*i>=a)return o}return n.groundAt(e,t,0)}update(e){this.marks.warned.length&&e.shown(`scenario`)<.5&&(this.marks.warned=[]),this.marks.lit=this.pointed??this.hovered;let t=e.mix.fundamentals>.5?this.marks.lit:null;return t!==this.lifted&&(this.lifted=t,this.atlas.engine.get(`tiles`)?.mark(t,null)),this.marks.step(e)}dispose(){this.unhook()}},a4=async({engine:e,world:t,inputs:n})=>{e.write(new bo(e));let r=await sy.open(e,t),i=new r2,a=new u2(r),o=new i4(r,i);n.on(`measure`,e=>a.set(e));let s=()=>{let e=n.get(`selected`),t=n.get(`pointed`);o.select(n.get(`areas`)?.chosen?null:e?.kind===`region`?e.id:n.get(`region`)),o.point(t?.kind===`region`?t.id:null)};for(let e of[`selected`,`region`,`pointed`,`areas`])n.on(e,s);return[o,function(e,t){let n=new ga,r=[],i=[],a={uHome:{value:new R(Z.land)},uAbroad:{value:new R(Z.abroad)}},o=e=>{r.push(e),n.add(e)},s=t=>(i.push(t),n.add(t.object),e.prepare(t),t),c=yy(e.world),l={uDeep:{value:new R(Z.water)},uShallow:{value:new R(Z.shelf)},uDepths:{value:c}};o(f_(m_(-12e3,-9e3,12e3,12e3),Sy,l,0));let u=[10,5,1].map(e=>({from:{10:0,5:.55,1:3}[e],set:s(function(e){let t=[],n=(e,n)=>t.push({id:e,points:n,color:Z.net,width:1}),r=t=>e===10||t%(e===5?10:5)!=0;for(let t=-180;t<=-40;t+=e)r(t)&&n(`m${t}`,Array.from({length:31},(e,n)=>mn(t,10+n*2)));for(let t=10;t<=70;t+=e)r(t)&&n(`p${t}`,Array.from({length:71},(e,n)=>mn(-180+n*2,t)));return new mr(t,{order:1})}(e))}));for(let{rect:e}of mi)o(f_(m_(...e),Sy,l,1.5));let d=f_(r0(e.states.map(({polygons:e})=>({polygons:e,tag:1}))),xy,a,3);o(d),e.shores.under(d),n.add(e.shores.object);let f=!1,p=null,m=[],h=``,g=()=>{f||(f=!0,e.rest().then(({neighbours:t,lakes:r,coasts:i,farCoasts:c})=>{o(f_(r0(t.map(({polygons:e})=>({polygons:e,tag:0}))),xy,a,2));let l=r.filter(e=>!e.great),u=l.map(t=>e2(t,e));o(f_(r0(l.map(({polygons:e},t)=>({polygons:e,tag:u[t]}))),Cy,{uInk:{value:new R(Z.shelf)}},4));let d=(e,t,n,r)=>({id:String(t),points:e,color:n,width:r}),f=l.flatMap(({polygons:e},t)=>e.flat().map(e=>({ring:e,from:u[t]})));p={set:s(new mr(f.map(({ring:e},t)=>d(e,t,Z.shore,1)),{order:5,gaps:xa,...gv})),from:f.map(e=>e.from),now:new Float64Array(f.length).fill(1)},s(new mr(c.map((e,t)=>d(e,t,Z.farCoast,1)),{order:5,...gv})),m=[new _v(i,{flat:{color:Z.coast,width:1.1,opacity:1},hex:null,plates:null},{order:6,gaps:xa,...mv}),new _v(i,{flat:pv,hex:null,plates:null},{order:7,gaps:xa,...hv})];for(let{set:t}of m)n.add(t.object),e.prepare(t);e.engine.invalidate()}))};return e.whenCalm(g),{id:`flatland`,object:n,update(n){let a=n.shown(`flatland`),o=Math.log2(n.scale).toFixed(1);g();for(let{material:e}of r)e.uniforms.uShown.value=a;if(p&&o!==h){h=o;let{set:e,now:t,from:n}=p,r=2**Number(o);n.forEach((n,i)=>{let a=_a(r,n);a!==t[i]&&e.style(String(i),{opacity:t[i]=a})})}for(let e of i)u.some(t=>t.set===e)||e.update(n,a);for(let e of m)e.update(n,a,t,wy);for(let{set:e,from:t}of u)e.update(n,a*(t?_a(n.scale,t):1));return e.shores.update(n,a,t)},dispose(){for(let e of r)e.geometry.dispose(),e.material.dispose();for(let e of i)e.dispose();for(let e of m)e.dispose();e.shores.dispose(),c.dispose()}}}(r,i),a,function(e,t,n){let{world:r,engine:i}=e,a=new ga,o=new Map,s=(t,n,i,s,c={})=>{let l=new _v(i,fy[n],{world:r,order:s,...c}),u=py[n];u&&o.set(l,u),t.push(l),a.add(l.set.object),e.prepare(l.set)},c=[],l=t=>e.seams.filter(e=>e.kind===t);s(c,`frame`,mi.map(({rect:[e,t,n,r]})=>[[e,t],[n,t],[n,r],[e,r],[e,t]]).map(e=>({points:e})),0,mv),s(c,`state`,l(`state`),1,mv),s(c,`part`,l(`part`),3,mv),s(c,`region`,l(`region`),4,mv);let u=[...l(`part`),...l(`region`)];s(c,`outline`,u,5,hv);let d=null,f=!1,p=()=>{f||(f=!0,e.rest().then(({countryLines:t,provinceLines:n})=>{let r=t.filter(({sides:e})=>e);s(c,`country`,r,2,mv),s(c,`abroad`,t.filter(({sides:e})=>!e),2,{...mv,sinks:!0}),s(c,`outline`,r,5,hv),u.push(...r),e.whenCalm(()=>void h(0)),e.whenCalm(()=>void h(1)),d=new mr(n.map((e,t)=>({id:String(t),points:e,color:Z.farCoast,width:1,opacity:.8})),{order:0,...gv}),a.add(d.object),e.prepare(d),i.invalidate()}))};e.whenCalm(p);let m=[],h=e=>m[e]??=(()=>{let t=e?r.fine:r.coarse,{region:n,sea:i,abroad:a}=function(e,t){let{grid:n,cell:r,region:i,cover:a}=e,o=new Map,s=t=>t<0||e.isWater(t)?0:i[t];for(let c=0;c<e.count;c++){let l=s(c);if(!l)continue;let[u,d]=n.center(r[c]);n.neighbors(r[c]).forEach((r,c)=>{let f=e.slotOf(r),p=s(f);if(p===l||p>l||!p&&f>=0&&i[f]===l)return;let m=p?`region`:f>=0&&a[f]===r_.foreign?`abroad`:`sea`,[h,g]=yi(c),[_,v]=yi(c+1),y=`${m} ${t[l]} ${p?t[p]:``}`,b=o.get(y)??[];o.set(y,b),b.push([[u+h*n.radius,d+g*n.radius],[u+_*n.radius,d+v*n.radius]])})}let c={region:[],sea:[],abroad:[]};for(let[e,t]of o){let[n,r,i]=e.split(` `);for(let e of s0(t))c[n].push({points:e,sides:[r,i||null]})}return c}(t,r.manifest.regions),o=[];return s(o,`hexCoast`,i,2),s(o,`link`,function(e,t,n){let r=({points:e})=>[e[0],e.at(-1)],i=([e,t])=>`${e.toFixed(3)} ${t.toFixed(3)}`,a=new Map;for(let t of e)for(let e of r(t))a.set(i(e),(a.get(i(e))??0)+1);let o=t.flatMap(e=>{let[t,n]=r(e);return i(t)===i(n)?[]:[t,n].map(t=>({at:t,region:e.sides[0]}))}),s=e.flatMap(e=>r(e).filter(e=>a.get(i(e))===1).map(t=>({end:t,sides:e.sides}))).flatMap(({end:e,sides:t})=>o.filter(({region:e})=>t.includes(e)).map(({at:n})=>({end:e,at:n,sides:t,away:Math.hypot(n[0]-e[0],n[1]-e[1])}))),c=new Set;return s.filter(({away:e})=>e<n).sort((e,t)=>e.away-t.away).flatMap(({end:e,at:t,sides:n})=>c.has(i(e))||c.has(`corner ${i(t)}`)?[]:(c.add(i(e)).add(`corner ${i(t)}`),[{points:[e,t],sides:n}]))}(u,i,1.7*t.grid.width),2),s(o,`plateAbroad`,a,2),s(o,`platePart`,n.filter(my),3),s(o,`plateRegion`,n.filter(e=>!my(e)),4),o})(),g=null,_=!1;return{id:`borders`,object:a,update(r){let s=r.shown(`borders`),l=r.mix.terminal+r.mix.flows,u=e=>{let t=o.get(e);return t===void 0||r.shown(t)>0};l>0&&p();for(let e of c)e.update(r,u(e)?s:0,n,t.heights);let f=r.mix.fundamentals>0||r.mix.hex>0&&n.isOn;for(let[e,i]of[1-r.detail,r.detail].entries()){let a=f&&i>0?h(e):m[e];for(let e of a??[])e.update(r,f&&u(e)?s*i:0,n,t.heights)}let v=r.shown(`stateLines`)>0?s:0;d?.update(r,v*l);let y=_a(r.scale,K.counties)*l;y>0&&!_&&(_=!0,gy().then(t=>{g=t,a.add(t.object),e.prepare(t),i.invalidate()})),g?.update(r,v*y)},dispose(){for(let e of[...c,...m.flatMap(e=>e??[])])e.dispose();d?.dispose(),g?.dispose()}}}(r,a,i),await y2(r,a)]},o4=`#a9c9a4`,s4=`#6d8370`,c4={physical_hub:`Market hub`,assessment_location:`Price location`,storage_hub:`Storage hub`,infrastructure:`Junction of pipelines`},l4=({name:e})=>e.split(`, `)[0],u4=({prices:e})=>e.find(e=>e.fit===`hub`),d4={hub:null,region:`The price of a wider area that holds this place.`,nearest:`The price of another market, the nearest one that has any.`},f4=`not in this edition`;function p4(e,{source:t,kinds:n,missing:r}){let{name:i,kind:a,about:o,price_basis:s,place_note:c,prices:l,source_url:u}=e,d=[],[f]=l;for(let e of l){let{price:{value:t,unit:n},change:r,gap:i}=e,a=r===null?null:`${O(r,n)} on the trading day before.`;d.push({name:e.fit===`hub`?l4(e):e.name,value:v(t,n),detail:[d4[e.fit],a].filter(Boolean).join(` `)||void 0}),i&&d.push({name:i.name,value:`${O(i.difference.value,i.difference.unit)} ${i.difference.unit===`c/gal`?`¢/gal`:i.difference.unit}`,detail:i.difference.note??void 0})}let m=!f&&e.left_out&&r!==null;return f||d.push({name:`Spot price`,value:m?f4:`no public price`,detail:m?r.text:s??void 0}),{title:i,subtitle:c4[a],evidence:`observed`,rows:d,note:[o,c??(f?null:n[a])].filter(Boolean).join(` `),period:f?.price.period?p(f.price.period):void 0,source:f?t:e.source,ref:f?.price.ref??void 0,link:m&&r.see?{name:r.see.text,url:r.see.url}:{name:`Read about this hub`,url:u}}}var m4=e=>[new lv(e,`hubs`,`hub`,[`hubs`],e=>{let t=e.get(`hubs`);return t?function(e){return e.hubs.map((t,n)=>{let r=u4(t),i=t.name.replace(/ \([^)]*\)|, [A-Z]{2}$/g,``),a=r?.gap?.difference,o=a&&`${O(a.value,a.unit)} ${a.unit===`c/gal`?`¢ vs Gulf Coast`:`$ vs Brent`}`;return{id:t.id,at:q(t.lon,t.lat),shape:`disc`,size:r?11:7,fill:r?o4:s4,seat:[0,1],label:r?{text:i,detail:[`${l4(r)} ${v(r.price.value,r.price.unit)}`,o].filter(Boolean).join(`
`),priority:W.value-20-n}:{text:i,priority:W.minor+60-n},card:p4(t,e),name:t.name,extent:r?v(r.price.value,r.price.unit):t.left_out?`price ${f4}`:`no public price`,weight:r?900-n:200-n}})}(t):[]})],h4=8,g4=Math.ceil((G.x1-G.x0)/h4)+1,_4=Math.ceil((G.y1-G.y0)/h4)+1,v4={x0:G.x0-h4/2,y0:G.y0-h4/2,wide:g4*h4,high:_4*h4};function y4(e,t,n,r){let i=new Float32Array(g4*_4);for(let n=0,r=0;n<_4;n++)for(let a=0;a<g4;a++,r++){let o=G.x0+a*h4,s=G.y0+n*h4,c=e.at(o,s),l=c<0&&t?t.at(o,s):-1;i[r]=c>=0?e.top(c):l>=0?t.top(l):gi}return x4(b4(i,n),r)}var b4=(e,t)=>S4(e,t,e=>{let t=e[0];for(let n of e)n>t&&(t=n);return t}),x4=(e,t)=>S4(e,t,e=>{let t=0;for(let n of e)t+=n;return t/e.length});function S4(e,t,n){let r=new Float32Array(2*t+1),i=e;for(let[e,a]of[[1,g4],[g4,_4]]){let o=new Float32Array(i.length);for(let s=0;s<i.length;s++){let c=e===1?s%g4:s/g4|0,l=s-c*e;for(let n=-t;n<=t;n++)r[n+t]=i[l+Math.min(Math.max(c+n,0),a-1)*e];o[s]=n(r)}i=o}return i}function C4(e){for(let t=2;t<e.length;t+=2)for(let n=t;n>0&&e[n]<e[n-2];n-=2)[e[n-2],e[n-1],e[n],e[n+1]]=[e[n],e[n+1],e[n-2],e[n-1]]}function w4({points:e,along:t,length:n},r,i=0){let a=Math.min(Math.max(r,0),n),o=e.length,s=Math.min(o-2,Math.floor(a/n*(o-1)));for(;s>0&&t[s]>a;)s--;for(;s<o-2&&t[s+1]<a;)s++;let c=e[s],l=e[s+1],u=(a-t[s])/Math.max(t[s+1]-t[s],1e-9),[d,f]=T4(e,s),[p,m]=T4(e,s+1),h=d+(p-d)*u,g=f+(m-f)*u,_=Math.hypot(h,g)||1;return{x:c[0]+(l[0]-c[0])*u-g/_*i,y:c[1]+(l[1]-c[1])*u+h/_*i,angle:Math.atan2(g,h)}}function T4(e,t){let n=e[Math.max(t-1,0)],r=e[Math.min(t+1,e.length-1)],i=r[0]-n[0],a=r[1]-n[1],o=Math.hypot(i,a)||1;return[i/o,a/o]}var E4=7,e3=7,t3={observed:0,estimated:1,illustrative:2},n3=.12,r3=60,i3={value:new Ca(1,1,1)},a3=260,o3=NaN,s3=0;function c3({scale:e,animate:t}){let n=Math.log2(e),r=performance.now();Math.abs(n-o3)<.56||(i3.value.x=2**(Number.isNaN(o3)?Math.round(n):o3),o3=Math.round(n),i3.value.y=2**o3,s3=r),i3.value.z=t?Math.min((r-s3)/a3,1):1}var l3=`
/** Length and half width of the arrow head that closes a ribbon of this half width, in pixels. */
vec2 headOf(float wide) { return vec2(clamp(wide * 2.3, 6.5, 46.0), max(wide * 1.5, 3.1)); }
`,u3=`
${rn}
${l3}
attribute vec2 spot, left;
attribute vec3 place;
uniform sampler2D uLanes, uCarpet;
uniform float uPerKbd, uShown, uLift, uSpare;

varying vec2 vAt, vWorld;            // km along and pixels to the left of the middle; position on the map
flat varying vec4 vInk, vForm, vMore;

vec4 lane(int k) { return texelFetch(uLanes, ivec2(k, int(place.z + 0.5)), 0); }

/** Offset to the left at a distance along the strip. \`offsetAt\` in layout.ts has the same steps. */
float offsetAt(float km) {
  vec2 a = lane(3).xy;
  if (km <= a.x) return a.y;
  for (int i = 1; i < 8; i++) {
    vec4 two = lane(3 + i / 2);
    vec2 b = (i & 1) == 1 ? two.zw : two.xy;
    if (km <= b.x) { float t = (km - a.x) / max(b.x - a.x, 1e-3); return mix(a.y, b.y, t * t * (3.0 - 2.0 * t)); }
    a = b;
  }
  return a.y;
}

void main() {
  vInk = lane(0); vForm = lane(1); vMore = lane(2);
  vInk.a *= uShown;
  vAt = vWorld = vec2(0.0);
  gl_Position = vec4(0.0, 0.0, 2.0, 1.0); // Behind everything: nothing is drawn.
  if (vInk.a < 0.004) return;

  // Only the arrow head needs more room than the ribbon itself. Everywhere else the strip is narrow, which saves many pixels.
  float wide = 0.5 * vForm.x * uPerKbd, toEnd = vForm.y - max(vMore.w * uSpare, 0.0) - place.x;
  vec2 head = headOf(wide);
  float reach = (toEnd - ${r3.toFixed(1)}) * uScale < head.x ? max(wide, head.y) + EDGE : wide + EDGE;
  vForm.x = wide;
  vAt = vec2(place.x, place.y * reach);
  vec2 at = spot + left * (offsetAt(place.x) * uPerKbd + vAt.y) / uScale;
  bool isAtSea = vMore.z > 3.5;
  vec2 cloth = texture(uCarpet, (at - vec2(${v4.x0.toFixed(1)}, ${v4.y0.toFixed(1)})) / vec2(${v4.wide.toFixed(1)}, ${v4.high.toFixed(1)})).rg;
  float ground = (isAtSea ? ${gi.toFixed(2)} : mix(cloth.x, cloth.y, uDetail)) * uRelief, lift = (isAtSea ? 0.22 : 1.0) * uLift * uRelief;
  vec3 world = vec3(at, ground + lift);
  #ifdef IS_SHADOW
    world = shadowAt(world, ground);
  #endif
  vWorld = world.xy;
  vec4 eye = viewMatrix * vec4(world, 1.0);
  gl_Position = projectionMatrix * eye;
  // Move the depth, and only the depth, a little towards the reader, so the ribbon never flickers against the ground.
  // The sea is flat, so little is enough there, and hulls can ride on top.
  float close = eye.z + (isAtSea ? 0.6 : BIAS) * -eye.z / (projectionMatrix[1][1] * uCanvas.y * 0.5);
  gl_Position.z = (projectionMatrix[2][2] * close + projectionMatrix[3][2]) / -close * gl_Position.w;
}`,d3=`
${rn}
${l3}
uniform vec3 uBeat;
uniform float uGap;                  // half the space between two ribbons, in pixels
uniform float uSpare;                // 1 while refining centres cover the ends of some ways
uniform vec4 uModes;                 // share of Hex World, Terminal, Fundamentals and Flows in this picture
varying vec2 vAt, vWorld;
flat varying vec4 vInk, vForm, vMore;

const float THIN = 0.6;              // Half width in pixels below which a ribbon gets fainter instead of thinner.

/** Distance to the edge of the ribbon in pixels, below 0 inside, with its arrow head where the way ends. */
float edgeOf(float across, float toEnd, float body, bool isClosed) {
  if (!isClosed) return max(across - body, -toEnd);
  vec2 head = headOf(body);
  float slope = head.x / length(head);
  return min(max(across - body, 0.7 * head.x - toEnd), max((across - head.y * toEnd / head.x) * slope, toEnd - head.x));
}

/** Coverage of one dash or dot of the pattern. */
float dashes(float km, float across, float body, float each, float rate, float aa) {
  float u = (fract(km / each) - 0.5) * each * rate;
  float gap = vForm.z < 1.5 ? abs(u) - 0.31 * each * rate : length(vec2(u, across)) - max(body, 0.9);
  return clamp(0.5 - gap / aa, 0.0, 1.0);
}

/** Light that travels the way the product goes: a soft front, and a long tail that is gone before the next front. */
float pulse(float km, float each, float rate, float cycles, float soft, float tail) {
  float ago = 1.0 - fract(km / each - cycles), behind = ago * each * rate;
  return exp(-behind / tail) * (1.0 - ago) * smoothstep(0.0, soft, behind);
}

void main() {
  vec2 slope = vec2(dFdx(vAt.y), dFdy(vAt.y));
  float aa = max(length(slope), 1e-3), across = abs(vAt.y);
  float km = vAt.x, spare = vMore.w * uSpare, start = (km + min(spare, 0.0)) * uScale, toEnd = (vForm.y - max(spare, 0.0) - km) * uScale;
  float wide = vForm.x, body = max(wide, THIN), faint = mix(0.4, 1.0, min(wide / THIN, 1.0));
  float open = mod(vMore.z, 4.0), tone = vMore.x, seed = vMore.y, blank = vForm.w;
  bool startsOpen = open == 1.0 || open == 3.0, endsOpen = open > 1.5;
  float far = edgeOf(across, toEnd, body, !endsOpen);

  float rest = min(startsOpen ? start : 1e5, endsOpen ? toEnd : 1e5); // Pixels to an open end, where the way leaves the map.
  float fade = smoothstep(0.0, 80.0, rest) * (startsOpen ? 1.0 : mix(0.4, 1.0, smoothstep(0.0, 60.0 + 5.0 * body, start)) * smoothstep(-1.0, 1.0, start));

  #ifdef IS_SHADOW
    float soft = 2.0 + 2.0 * uRelief;
    float dark = (1.0 - smoothstep(-soft * 0.6, soft, far)) * mix(0.30, 0.42, uRelief) * faint * (1.0 - 0.8 * blank);
    gl_FragColor = vec4(0.0, 0.0, 0.0, dark * vInk.a * fade * min(tone, 1.0));
    if (gl_FragColor.a < 0.004) discard;
  #else
    // A closed end begins with a bar across, like a quay. Ribbons that start side by side share one.
    float quay = startsOpen ? 0.0 : clamp(2.3 - start, 0.0, 1.0) * clamp(0.5 - (across - body - uGap) / aa, 0.0, 1.0);
    float inside = clamp(0.5 - far / aa, 0.0, 1.0), strong = clamp(tone - 1.0, 0.0, 1.0), flows = uModes.w, whole = vInk.a * max(fade, quay) * min(tone, 1.0);
    vec3 paint = mix(mix(vInk.rgb, haze(vInk.rgb, vWorld), uRelief), vec3(0.24, 0.29, 0.32), blank);
    float around = exp(-max(far, 0.0) / 3.2) * (1.0 - smoothstep(0.4 * EDGE, EDGE, far)) * (1.0 - inside) * (0.10 + 0.16 * strong + 0.06 * flows) * (1.0 - blank) * min(body / 2.0, 1.0) * whole;
    // Half of all pixels lie beside the ribbon. There is only its faint light, so the rest of the work can be left out.
    if (inside + quay <= 0.0) {
      if (around < 0.004) discard;
      gl_FragColor = vec4(linearToOutputTexel(vec4(paint, 1.0)).rgb * around, around * 0.3);
      return;
    }
    vec2 beats = uBeat.xy, patternKm;

    // What a source reported is solid. Long dashes are model output, dots are only there to help the reader.
    if (vForm.z > 0.5) {
      patternKm = (vForm.z < 1.5 ? max(26.0, 3.4 * body) : max(6.5, 5.2 * body)) / beats;
      float on = dashes(km, vAt.y, body, patternKm.y, uScale, aa);
      if (uBeat.z < 1.0) on = mix(dashes(km, vAt.y, body, patternKm.x, uScale, aa), on, uBeat.z);
      // An empty outline already says that there is no figure, so it needs no pattern.
      inside *= mix(on, 1.0, blank);
    }
    // Beyond the map the path is only a hint, so a ribbon ends in rows of dots that get smaller.
    if (rest < 170.0) {
      float cell = 2.0 * body / max(floor(body / 3.0 + 0.5), 1.0), pace = max(cell, 4.5);
      vec2 at = vec2((fract(rest / pace) - 0.5) * pace, (fract((vAt.y + body) / cell) - 0.5) * cell);
      float dotted = clamp(0.5 - (length(at) - cell * mix(0.16, 0.6, smoothstep(0.0, 150.0, rest))) / aa, 0.0, 1.0);
      inside *= mix(dotted, 1.0, smoothstep(120.0, 170.0, rest));
    }

    // A thin ribbon is one clean line. Only a wide one has room for an edge, a sheen and glass in between.
    float bend = min(across / body, 1.0), room = smoothstep(1.3, 3.4, body), rim = inside * clamp((far + 0.9) / aa + 0.5, 0.0, 1.0);
    // Only the side towards the low sun catches its light. Ribbons side by side stay apart, and do not look like rails.
    float facing = dot(normalize(slope + 1e-5), vec2(-0.7, 0.7)), sunny = 0.5 + 0.5 * clamp(facing * sign(vAt.y) * 1.6, -1.0, 1.0);
    float sheen = (vAt.y / body - 0.5 * facing) / 0.26;
    sheen = exp(-sheen * sheen) * smoothstep(3.0, 9.0, body) * mix(0.35, 1.0, uRelief) * (1.0 - blank);

    // The light fills the ribbon. Its middle runs ahead and its sides lag, as in a pipe, so nobody takes it for paint on a road.
    // The space between two lights is fixed for each ribbon. If it followed the width, every zoom would make the lights race.
    float stout = min(body, 20.0), each = 300.0 + 140.0 * fract(seed * 7.31), soft = 10.0 + 3.4 * stout, tail = 54.0 + 6.5 * stout;
    float reach = km + 0.8 * body * bend * bend / uScale, cycles = uTime * 15.0 / each + hash1(seed * 41.0);
    float lit = pulse(reach, each / beats.y, uScale, cycles, soft, tail);
    if (uBeat.z < 1.0) lit = mix(pulse(reach, each / beats.x, uScale, cycles, soft, tail), lit, uBeat.z);
    float light = lit * (1.0 - 0.45 * bend * bend) * (1.0 - blank) * mix(0.76, 0.62, flows);

    float glass = mix(0.80, (mix(0.44, 0.58, max(flows, uModes.y)) + 0.16 * strong) * (0.90 + 0.22 * bend * bend), room);
    float alpha = mix(glass + 0.12 * sheen, max(mix(0.80, mix(0.46, 0.92, sunny), room), glass), rim);
    // No data: two quiet lines with nothing between them.
    alpha = mix(alpha, mix(0.05, 0.44, rim), blank);
    alpha = max(mix(alpha, 0.96, light) * inside * faint, quay * mix(0.55, 0.9, faint)) * whole;
    paint *= mix(1.0, mix(0.62, 1.08, sunny), rim * room * (1.0 - blank));
    // White light turns copper pink, so copper glows in a warmer tone.
    vec3 pale = pow(vInk.rgb / max(vInk.r, max(vInk.g, vInk.b)), vec3(mix(0.2, 0.4, step(vInk.b, vInk.r))));
    vec3 bright = mix(paint, pale, clamp(light + 0.13 * sheen + quay * 0.25 + rim * sunny * (0.05 + 0.25 * strong), 0.0, 0.85));

    if (alpha + around < 0.004) discard;
    // Colours are mixed here and blended as they are: glass covers the ground, the faint light around it only adds.
    vec4 front = linearToOutputTexel(vec4(bright, 1.0)), halo = linearToOutputTexel(vec4(paint, 1.0));
    gl_FragColor = vec4(front.rgb * alpha + halo.rgb * around, alpha + around * 0.3);
  #endif
}`,f3=class{object=new ga;uniforms;body;shadow;meshes=[];table=new wa(new Float32Array(e3*4),e3,1,is,fa);strips=[];constructor(e){this.uniforms={...U,uBeat:i3,uLanes:{value:this.table},uCarpet:{value:e.texture},uPerKbd:{value:.01},uShown:{value:1},uLift:{value:1},uGap:{value:0},uSpare:{value:0},uModes:{value:[1,0,0,0]}};let t={uniforms:this.uniforms,vertexShader:u3,fragmentShader:d3,transparent:!0,depthWrite:!1,side:2};this.shadow=new ge({...t,defines:{IS_SHADOW:1,EDGE:`5.0`,BIAS:`1.6`}}),this.body=new ge({...t,defines:{EDGE:`7.0`,BIAS:`2.6`},blending:5,blendSrc:201,blendDst:205})}set(e){this.strips=e;for(let e of this.meshes)e.geometry.dispose();if(this.object.clear(),this.meshes=[],!e.length)return;this.table.dispose(),this.table=new wa(new Float32Array(e3*4*e.length),e3,e.length,is,fa),this.table.minFilter=this.table.magFilter=B,this.uniforms.uLanes.value=this.table;let t=function(e){let t=[],n=[];e.forEach(({leg:e,isAtSea:r},i)=>{let a=r?[1,-1]:[1,0,-1],o=h3(e,r),s=t.length/E4;o.forEach((r,o)=>{let[c,l]=e.points[r],[u,d]=T4(e.points,r);for(let n of a)t.push(c,l,-d,u,e.along[r],n,i);if(o!==0)for(let e=0;e<a.length-1;e++){let t=s+o*a.length+e,r=t-a.length;n.push(r,r+1,t+1,r,t+1,t)}})});let r=new bt,i=new Float32Array(t),a=t.length/E4,o=(e,t)=>{let n=new Float32Array(a*t);for(let r=0;r<a;r++)for(let a=0;a<t;a++)n[r*t+a]=i[r*E4+e+a];return new dt(n,t)};return r.setAttribute(`spot`,o(0,2)),r.setAttribute(`left`,o(2,2)),r.setAttribute(`place`,o(4,3)),r.setIndex(new dt(a>65535?new Uint32Array(n):new Uint16Array(n),1)),r}(e);this.meshes=[this.shadow,this.body].map((e,n)=>{let r=new hn(t,e);return r.frustumCulled=!1,r.renderOrder=n,this.object.add(r),r})}style(e,t){let{leg:n,isAtSea:r}=this.strips[e],i=this.table.image.data,{r:a,g:o,b:s}=m3(t.color),c=e*e3*4,l=t.knots.at(-1)??0;i.set([a,o,s,t.opacity,t.width,n.length,t3[t.evidence],t.blank,t.tone,e*.618%1,Number(n.open[0])+2*Number(n.open[1])+4*Number(r),n.spare],c);for(let e=0;e<8;e++)i.set([t.knots[e*2]??1e9,t.knots[e*2+1]??l],c+12+e*2);this.table.needsUpdate=!0}update(e,t,n,r){c3(e);let{uniforms:i}=this,{hex:a,terminal:o,fundamentals:s,flows:c}=e.mix;i.uShown.value=t,i.uPerKbd.value=n,i.uGap.value=r*n/2,i.uSpare.value=(1-_a(e.scale,K.largeRefineries))*a,i.uLift.value=ao(e.scale)*.05,i.uModes.value=[a,o,s,c],this.meshes[0]&&(this.meshes[0].visible=e.quality!==`low`);let{parent:l}=this.object;l&&l.isGroup&&(this.object.renderOrder=l.renderOrder)}dispose(){for(let e of this.meshes)e.geometry.dispose();this.body.dispose(),this.shadow.dispose(),this.table.dispose(),this.object.clear()}},p3=new Map,m3=e=>{let t=p3.get(e);return t||p3.set(e,t=new R(e)),t};function h3({points:e,along:t},n){if(!n)return e.map((e,t)=>t);let r=[0];for(let n=2;n<e.length;n++){let i=r.at(-1),a=e[i],o=e[n],s=Math.hypot(o[0]-a[0],o[1]-a[1])||1,c=0;for(let t=i+1;t<n;t++)c=Math.max(c,Math.abs((e[t][0]-a[0])*(o[1]-a[1])-(e[t][1]-a[1])*(o[0]-a[0]))/s);(c>n3||t[n]-t[i]>r3)&&r.push(n-1)}return[...r,e.length-1]}var g3=class{cols;rows;cells;sums=null;constructor(e,t){this.cols=Math.ceil(e/6),this.rows=Math.ceil(t/6),this.cells=new Uint8Array(this.cols*this.rows)}add(e,t,n){let r=Math.max(Math.floor((e-n)/6),0),i=Math.min(Math.floor((e+n)/6),this.cols-1),a=Math.max(Math.floor((t-n)/6),0),o=Math.min(Math.floor((t+n)/6),this.rows-1);for(let e=a;e<=o;e++)this.cells.fill(1,e*this.cols+r,e*this.cols+Math.max(i,r-1)+1);this.sums=null}under({x0:e,y0:t,x1:n,y1:r}){let i=this.sums??=this.count(),a=this.cols+1,o=(e,t)=>Math.min(Math.max(Math.round(e/6),0),t),s=o(e,this.cols),c=o(n,this.cols),l=o(t,this.rows)*a,u=o(r,this.rows)*a;return i[u+c]-i[l+c]-i[u+s]+i[l+s]}count(){let{cols:e,rows:t,cells:n}=this,r=e+1,i=new Uint32Array(r*(t+1));for(let a=0;a<t;a++)for(let t=0,o=0;t<e;t++)o+=n[a*e+t],i[(a+1)*r+t+1]=i[a*r+t+1]+o;return i}};function _3(e,{camera:t,detail:n},r){return(e?.written()??[]).flatMap(({priority:e,box:i,covers:a,x:o,y:s,z:c=0})=>{if(e<W.asset+100)return[];if(!a)return[i];let[l,u,d]=a,f=t.screenOf(o,s,(r.heightAt(o,s,n)+c)*U.uRelief.value);return[i,{x0:f.x-l,y0:f.y-u,x1:f.x+l,y1:f.y+d}]})}var v3=new WeakMap;function y3(e,t,n,r=[]){let i=v3.get(n);if(i?.key===e)return i.sight;let a={...b3(t,n),names:r};return v3.set(n,{key:e,sight:a}),a}function b3(e,{movements:{lanes:t,perKbd:n},carpet:r}){let{camera:i,scale:a,bounds:[o,s,c,l]}=e,{padding:u,width:d,height:f}=i,p={x0:u.left,y0:u.top,x1:d-u.right,y1:f-u.bottom},m=new g3(d,f),h=new g3(d,f),g=new Map;for(let e=24;e<f;e+=48)for(let t=24;t<d;t+=48){let n=i.groundAt(t,e);n&&r.heightAt(n[0],n[1],0)>-1.2+1.5&&h.add(t,e,23)}for(let u of t){if(u.shown<.5||u.width<=0)continue;let t=[],d=u.width*n/2+1,f=120/a;u.corridor.legs.forEach((h,g)=>{let _=Math.max(2,Math.ceil(h.length/Math.max(12,8/a))),v=null;for(let y=0;y<=_;y++){let[b,x]=h.points[Math.round(y/_*(h.points.length-1))];if(b<o-f||b>c+f||x<s-f||x>l+f){v=null;continue}let S=h.length*y/_,C=o6(u,g,S,e,n),w=i.screenOf(C.x,C.y,s6(u,C,e,r)),T=Math.min(h.open[0]?S:1/0,h.open[1]?h.length-S:1/0)*a,E={x:C.x,y:C.y,sx:w.x,sy:w.y,rest:T},D=w.depth>0&&w.x>p.x0+4&&w.x<p.x1-4&&w.y>p.y0+4&&w.y<p.y1-4;if(D&&t.push(E),D||v){let e=v??E,t=Math.max(1,Math.ceil(Math.hypot(E.sx-e.sx,E.sy-e.sy)/6));for(let n=1;n<=t;n++)m.add(e.sx+(E.sx-e.sx)*n/t,e.sy+(E.sy-e.sy)*n/t,d)}v=D?E:null}}),t.length&&g.set(u,t)}return{seen:g,ribbons:m,land:h,area:p,isAlone:t.some(e=>e.change?.isAlone)}}var x3={perPixel:{TOTAL:280,CRUDE:230,GASOLINE:100,GASOLINE_FIN:60,GASOLINE_CONV:60,GASOLINE_RFG:20,GASOLINE_BC:100,CBOB:95,RBOB:40,DISTILLATE:56,ULSD:54,DIST_LS:10,DIST_HS:10,JET:36,RESID:14,ETHANOL:28,RENEWABLE_DIESEL:7,BIODIESEL:3,OTHER_BIOFUELS:2},other:50,at:.3,growth:.36,until:6,modes:{hex:1,terminal:.4,fundamentals:1,flows:1.4},gap:1.3,change:20},S3=e=>x3.perPixel[e]??x3.other;function C3(e,t,n){let{modes:r,growth:i,at:a,until:o}=x3;return(n.hex*r.hex+n.terminal*r.terminal+n.fundamentals*r.fundamentals+n.flows*r.flows)*(Math.min(t,o)/a)**i/S3(e)}function w3(e){let t=10**Math.floor(Math.log10(e));return[1,2,5,10].map(e=>e*t).reduce((t,n)=>Math.abs(Math.log(n/e))<Math.abs(Math.log(t/e))?n:t)}var T3={amounts:[50,75,100,150,200,250,300,400,500],most:60};function E3(e){return T3.amounts.find(t=>e.reduce((e,n)=>e+e6(n,t),0)<=T3.most)??T3.amounts.at(-1)}var e6=(e,t)=>Math.round((e??0)/t),t6=`kb/d`,n6=`Volume reported by EIA. The path is illustrative.`,r6=`#8b98a1`,i6=`#d4605a`,a6=e=>e===`CRUDE`?ir.crude:ir.product;function o6(e,t,n,r,i,a=0){return w4(e.corridor.legs[t],n,(function(e,t){if(!e.length)return 0;if(t<=e[0])return e[1];for(let n=2;n<e.length;n+=2){if(t>e[n])continue;let r=(t-e[n-2])/Math.max(e[n]-e[n-2],1e-6),i=r*r*(3-2*r);return e[n-1]+(e[n+1]-e[n-1])*i}return e.at(-1)}(e.knots[t],n)+a*e.width)*i/r.scale)}var s6=(e,{x:t,y:n},r,i)=>(e.corridor.bed===`sea`?-1.2:i.heightAt(t,n,r.detail))*U.uRelief.value,c6=class{id;sea;write;object;ribbons;lanes=[];version=-1;drawn=-1;written={key:``,list:[],at:0};constructor(e,t,n){this.id=e,this.sea=t,this.write=n,this.ribbons=new f3(t.carpet),this.object=this.ribbons.object}update(e){let{movements:t}=this.sea,n=t.step(e);return t.version!==this.version&&(this.version=t.version,this.lanes=t.lanes.filter(({layer:e})=>e===this.id),this.ribbons.set(this.lanes.flatMap(({corridor:e})=>e.legs.map(t=>({leg:t,isAtSea:e.bed===`sea`})))),this.drawn=-1),t.drawn!==this.drawn&&(this.drawn=t.drawn,this.style()),this.ribbons.update(e,e.shown(this.id),t.perKbd,x3.gap*t.unit),n||this.lanes.some(t=>t.shown>0&&t.blank<1&&f6(t,e))}labels(e){let{movements:t}=this.sea,{view:n,camera:r}=e,{left:i,right:a,top:o,bottom:s}=r.padding,c=performance.now(),l=this.sea.names?.(e)??[],u=[n.x,n.y,n.scale,n.bearing,n.pitch,e.mix.hex,e.mix.flows,r.width,r.height,i,a,o,s,t.placed,...l.flatMap(({x0:e,y0:t,x1:n,y1:r})=>[e,t,n,r].map(Math.round))].join(),d=e.moving||t.isMoving||Object.values(e.mix).some(e=>e>0&&e<1);return u!==this.written.key&&!(d&&c-this.written.at<200)&&(this.written={key:u,list:this.write(e,this.sea,y3(u,e,this.sea,l)),at:c},this.sea.again?.()),this.written.list}pick(e,t,n){let{movements:{perKbd:r},carpet:i}=this.sea,{camera:a,scale:o}=n,s=a.groundAt(e,t);if(!s)return null;let c=null;for(let l of this.lanes){if(l.shown<.3)continue;let u=l.width*r/2,d=(Math.abs(l.knots.flat().reduce((e,t,n)=>n%2?Math.max(e,Math.abs(t)):e,0))*r+u+l6+60)/o;l.corridor.legs.forEach((f,p)=>{let[m,h,g,_]=d6(f);if(s[0]<m-d||s[0]>g+d||s[1]<h-d||s[1]>_+d)return;let v=Math.max(10,9/o),y=Math.max(1,Math.ceil(f.length/v)),b=d+1.5*v,x=null;for(let d=0;d<=y;d++){let[m,h]=f.points[Math.round(d/y*(f.points.length-1))];if(Math.abs(m-s[0])>b||Math.abs(h-s[1])>b){x=null;continue}let g=o6(l,p,f.length*d/y,n,r),_=s6(l,g,n,i),v=a.screenOf(g.x,g.y,_);if(x){let n=v.x-x.x,r=v.y-x.y,i=Math.min(1,Math.max(0,((e-x.x)*n+(t-x.y)*r)/(n*n+r*r||1))),s=Math.max(Math.hypot(e-x.x-n*i,t-x.y-r*i)-u*a.scaleAt(v.depth)/o,0)+3;s<=l6+3&&s<(c?.distance??1/0)&&(c={kind:`flow`,layer:this.id,id:l.edge,x:x.place.x+(g.x-x.place.x)*i,y:x.place.y+(g.y-x.place.y)*i,distance:s})}x={place:g,x:v.x,y:v.y}}})}return c}path(e){return this.lanes.filter(({edge:t})=>t===e).flatMap(({corridor:e})=>e.legs.map(({points:e})=>e))}card({id:e}){let t=this.lanes.filter(t=>t.edge===e),n=t.find(({change:e})=>!e)??t[0];return n?h6(n,t,this.sea.movements):null}list(e){let t=new Map;for(let n of this.lanes){if(n.shown<.5||n.change||t.has(n.edge)||!f6(n,e))continue;let r=n.corridor.legs[0],{x:i,y:a}=w4(r,r.length/2),o=n.facts?.volume.value??n.volume;t.set(n.edge,{hit:{kind:`flow`,layer:this.id,id:n.edge,x:i,y:a,distance:0},name:p6(n),size:o===null?`no data`:v(o,t6),weight:(o??0)*1e3})}return[...t.values()]}dispose(){this.ribbons.dispose(),this.sea.release?.()}style(){let e=a6(this.sea.movements.product),t=0;for(let n of this.lanes){let r=n.change&&(n.change.scenario??0)<(n.change.base??0);for(let i of n.knots)this.ribbons.style(t++,{color:r?n.change?.isAlone?i6:r6:e,opacity:n.shown,width:n.width,evidence:n.evidence,tone:n.tone+(2-n.tone)*n.lit,blank:n.blank,knots:i})}}},l6=6,u6=new WeakMap;function d6(e){let t=u6.get(e);if(!t){let n=e.points.map(e=>e[0]),r=e.points.map(e=>e[1]);u6.set(e,t=[Math.min(...n),Math.min(...r),Math.max(...n),Math.max(...r)])}return t}function f6(e,{bounds:[t,n,r,i]}){return e.corridor.legs.some(e=>{let a=d6(e);return a[0]>r||a[2]<t||a[1]>i||a[3]<n?!1:e.points.some(([e,a],o)=>o%4==0&&e>t&&e<r&&a>n&&a<i)})}var p6=({originName:e,destinationName:t,facts:n})=>`${n?.origin_name??e} to ${n?.destination_name??t}`,m6=[[`cost`,`Typical cost`],[`days`,`Typical time`],[`capacity`,`Published capacity`]];function h6(e,t,{period:n,source:r}){let{facts:i,past:a,corridor:o}=e,s=t.find(e=>e.change)?.change,c=[],l=i?i.volume.value:e.change?e.change.base:e.volume;if(c.push({name:`Volume`,value:l===null?`no data`:v(l,t6),detail:i?.volume.note??void 0}),i){let{change:e,yoy:t,avg:n,years:r}=i.volume;e!==null&&c.push({name:`Change on the month`,value:`${O(e,t6)} ${t6}`}),t!==null&&c.push({name:`Change on the year`,value:`${O(t,t6)} ${t6}`}),n!==null&&c.push({name:`${r}-year average for the month`,value:v(n,t6)}),i.high?.value&&c.push({name:`Highest month in five years`,value:v(i.high.value,t6),detail:i.high.month?`${C(i.high.month)}. This is not a capacity.`:void 0});let a=[...i.members].filter(({value:e})=>e).sort((e,t)=>(t.value??0)-(e.value??0)).slice(0,4);a.length>1&&c.push({name:`Largest partners`,value:a.map(e=>`${e.name} ${h(e.value,t6)}`).join(`, `)})}else a&&c.push({name:`Highest month in the history`,value:v(a.peak,t6)});if(s){let e=(s.scenario??0)-(s.base??0);c.push({name:s.word??`With the scenario`,value:s.scenario===null?`no movement`:v(s.scenario,t6),detail:`${O(e,t6)} ${t6}. ${s.word?`The answer of a model`:`Estimated by the scenario model`}, not observed.`})}c.push(...(i?.ways??[]).flatMap((e,t,n)=>function(e,t){let n=t?`, ${e.name.toLowerCase()}`:``,r=m6.flatMap(([t,r])=>{let i=e[t];if(!i)return[];let a=[`${i.basis}${i.dated?`, ${i.dated}`:``}.`,i.low<i.high&&`Between ${h(i.low,i.unit)} and ${h(i.high,i.unit)}.`,t===`capacity`&&`For all products together.`,`Source: ${i.source}.`];return[{name:`${r}${n}`,value:v(i.value,i.unit),detail:a.filter(Boolean).join(` `)}]});return e.lines.length&&r.push({name:`Pipelines on record${n}`,value:e.lines.join(`, `)}),r}(e,n.length>1))),c.push({name:`Path drawn`,value:o.basis});let u=e.origin===`US`||e.destination===`US`?` EIA reports this trade for the whole country, not by region.`:``;return{title:p6(e),subtitle:e.wayName||void 0,evidence:l===null&&s?`estimated`:e.evidence,note:n6+u,rows:c,period:n?C(n):void 0,source:r||void 0,ref:i?.volume.ref??void 0}}var g6={gulf:`-94.2,29.45 -93.75,28.75@gulf -92.9,27.9`,strait:`-90.6,26.5 -87.6,25.2 -84.7,24.2 -82.5,23.85@strait -81.0,24.05 -79.85,24.75 -79.3,26.15@florida -79.3,27.4`,yucatan:`-90.9,25.7 -88.4,23.6 -86.5,22.3 -85.75,21.6@yucatan`,harbor:`-73.93,40.42 -73.75,40.15@harbor -73.5,39.8`,losAngeles:`-118.15,33.62 -118.07,33.32@losAngeles -118.05,33.0`,lakes:`-83.3,41.75 -81.9,42.05 -80.3,42.4 -79.25,42.85 -79.1,43.35 -78.0,43.62 -76.6,43.75 -75.9,44.35 -74.9,45.0 -73.7,45.45 -72.9,46.1 -71.2,46.8 -69.7,47.9 -67.9,48.95 -65.4,49.4 -62.9,48.9 -61.0,48.1 -59.9,47.4 -58.2,46.3 -55.4,45.3 ~`,waterLevel:`-90.2,41.75 -87.75,41.62@chicago -86.2,41.65 -83.6,41.6 -81.7,41.42 -80.1,42.05 -78.85,42.85 -76.2,43.05 -74.1,42.8 -73.9,41.9@hudson -74.05,41.3`,southernTranscon:`-94.7,39.0 -97.35,37.4 -99.3,36.5 -101.85,35.25@transcon -104.4,34.45 -106.7,34.7 -108.8,35.5 -111.6,35.2 -114.4,34.95 -116.9,34.85 -117.35,34.2`},_6={gulf:`P1, P1-Mexico, Canada, Eastern Canada, Northwest Europe, Mediterranean, West Africa, Middle East, India, Singapore and Southeast Asia, Northeast Asia crude, Other, Caribbean, South America, Northeast Asia, P5, Central America`,harbor:`Eastern Canada, Canada, Northwest Europe, Mediterranean, West Africa, Middle East, India, Singapore and Southeast Asia, Other, South America, Caribbean, Northeast Asia, P5, Central America, Mexico, P3`,losAngeles:`Mexico, Central America, P3, P1, Caribbean, Northwest Europe, Mediterranean, West Africa, South America, Other, Middle East, India, Singapore and Southeast Asia, Northeast Asia`,maine:`P1-Eastern Canada, P3-Canada`,cairo:`P3-P2, P2-P3`,ohio:`P2-P1, P3-P2`,chicago:`P1-P5, P1-P2, P2-P1, P4-P1`,transcon:`P1-P5, P2-P5`};_6.strait=_6.florida=_6.yucatan=_6.gulf,_6.saintJohn=_6.maine,_6.memphis=_6.batonRouge=_6.cairo,_6.evansville=_6.ohio,_6.hudson=_6.chicago;var v6=`The Panama Canal`,y6=`The Straits of Florida`,b6={"P3-P1 pipeline":[`-95.0,30.35 -93.3,30.62 -91.6,30.85 -89.6,31.65 -88.6,32.4 -87.4,33.05 -85.9,33.6 -84.4,33.98 -83.2,34.25 -81.9,34.85 -80.9,35.4 -79.8,36.2 -78.5,37.4 -77.7,38.55 -77.05,39.25 ^ -76.4,39.7 -75.6,40.05 -74.5,40.46`,`Colonial and Plantation pipelines, Houston to Linden`],"P3-P2 pipeline":[`-95.75,30.7 -96.15,31.8 -96.3,33.1 -96.3,34.7 -95.95,35.75 -95.2,36.45 -94.2,37.05 -92.4,38.0 -90.8,38.6 -89.9,39.15 -89.3,39.8`,`Explorer Pipeline, Houston by Tulsa to Wood River`],"P3-P2 pipeline crude":[`-103.0,31.95 -101.4,32.35 -100.0,33.0 -98.55,33.85 -97.45,35.0 -97.15,35.6`,`Basin Pipeline, Permian Basin to Cushing`],"P2-P3 pipeline crude":[`-96.6,35.55 -96.35,34.3 -96.0,32.9 -95.7,31.5 -95.55,30.5`,`Seaway and Marketlink pipelines, Cushing to Houston`],"P2-P4 pipeline":[`-97.2,37.85 -98.6,37.95 -100.4,38.45 -102.4,39.1 -104.3,39.65`,`Chase Pipeline, El Dorado to Denver`],"P4-P2 pipeline":[`-104.3,41.15 -102.4,41.2 -100.6,41.15 -98.7,40.85 -97.2,40.75`,`Products pipelines from Cheyenne by North Platte to Lincoln`],"P4-P2 pipeline crude":[`-104.45,42.0 -103.7,41.1 -101.9,40.15 -99.9,39.45 -98.3,38.75 -97.3,37.6 -97.05,36.55`,`Pony Express Pipeline, Guernsey to Cushing`],"P2-P4 pipeline crude":[`-103.7,47.7 -104.2,47.0 -104.75,46.0 -105.2,45.0 -105.3,43.9 -105.1,42.8`,`Double H Pipeline, Bakken to Guernsey`],"P1-P2 pipeline":[`-75.9,40.15 -77.0,40.3 -78.4,40.42 -79.6,40.45 -80.7,40.62 -82.2,40.78 -83.9,40.8`,`Laurel and Buckeye pipelines, Philadelphia by Pittsburgh to Lima`],"P4-P3 pipeline":[`-109.3,41.5 -109.2,40.4 -108.8,38.8 -108.2,37.0 -107.2,35.5 -105.4,34.0 -103.6,32.9`,`Mid-America Pipeline, Wyoming to Hobbs`],"P3-P4 pipeline":[`-101.5,35.75 -102.0,36.7 -102.9,37.8 -103.9,38.85 -104.6,39.5`,`Phillips 66 products pipeline, Borger to Denver`],"P3-P5 pipeline":[`-96.6,30.6 -98.2,31.35 -100.3,32.0 -102.4,31.95 -104.6,31.75 -106.4,31.85 -107.9,32.25 -109.3,32.2 -110.7,32.2 -111.7,32.9`,`Products pipelines from Houston to El Paso, then the SFPP East Line to Phoenix`],"P4-P5 pipeline":[`-112.0,41.1 -112.7,41.9 -113.8,42.55 -115.2,43.0 -116.6,43.75 -117.7,44.75 -118.7,45.9 -119.0,46.5`,`Northwest products pipeline, Salt Lake City by Boise to Pasco`],"P3-P1 marine":[`gulf strait -79.75,29.2 -79.7,30.8 -78.9,32.2 -77.2,33.5 -75.8,34.6 -74.95,35.6 -74.65,37.0 -74.2,38.2 -73.75,39.2 -harbor`,`Coastal lanes through the Straits of Florida and past Cape Hatteras`],"P3-P2 marine":[`-91.15,30.6@-batonRouge -91.55,31.1 -91.1,31.9 -90.95,32.6 -91.1,33.5 -90.7,34.45 -90.1,35.1@-memphis -89.65,36.1 -89.2,36.75@-cairo -88.5,37.1 -88.0,37.75 -87.2,37.85@evansville -86.4,38.05 -85.75,38.25@ohio -85.2,38.7 -84.6,39.05`,`Barges up the Mississippi and the Ohio to Cincinnati`],"P2-P3 marine":[`-90.35,38.75 -90.2,38.2 -89.75,37.7 -89.45,37.25 -89.2,36.75@cairo -89.65,36.1 -90.1,35.1@memphis -90.7,34.45 -91.1,33.5 -90.95,32.6 -91.1,31.9 -91.55,31.1 -91.15,30.6@batonRouge`,`Barges down the Mississippi, St. Louis to Baton Rouge`],"P2-P1 marine":[`-87.9,37.85 -87.2,37.85@evansville -86.4,38.05 -85.75,38.25@ohio -85.2,38.7 -84.5,39.05 -83.7,38.68 -82.65,38.5 -82.05,38.85 -81.55,39.3 -80.85,39.7 -80.65,40.25 -80.15,40.5`,`Barges up the Ohio, Evansville to Pittsburgh`],"P3-P5 marine":[`gulf yucatan -84.7,19.9 -83.6,17.9 ~ | ~ -108.8,17.7 -111.4,20.9 -114.3,24.6 -116.8,28.3 -118.4,31.2 -losAngeles`,v6],"P1-P5 marine":[`harbor -73.6,37.0 -73.4,32.0 -73.5,25.5 -74.0,20.6 -75.0,18.0 ~ | ~ -108.8,17.7 -111.4,20.9 -114.3,24.6 -116.8,28.3 -118.4,31.2 -losAngeles`,v6],"P2-P1 rail":[`-95.9,42.0 -93.6,41.95 waterLevel`,`CSX from Chicago along the lakes to the Hudson and Newark`],"P2-P1 rail crude":[`-102.6,48.1 -100.6,47.9 -97.6,46.9 -94.2,45.3 -91.6,43.9 waterLevel`,`BNSF from the Bakken to Chicago, then CSX to the Hudson and Newark`],"P2-P3 rail":[`-93.7,41.3 -94.45,39.2 -94.5,37.2 -94.35,35.4 -94.1,33.6 -93.85,32.4 -93.9,31.1`,`The railway from Kansas City by Shreveport to Beaumont`],"P2-P3 rail crude":[`-102.6,47.7 -100.8,46.6 -98.4,44.4 -96.8,42.6 -95.6,41.0 -94.55,39.2 -94.5,37.2 -94.35,35.4 -94.1,33.6 -93.85,32.4 -93.9,31.1`,`BNSF from the Bakken to Kansas City, then by Shreveport to Beaumont`],"P2-P5 rail":[`-94.4,41.0 southernTranscon`,`BNSF Southern Transcon, Kansas City to Los Angeles`],"P2-P5 rail crude":[`-103.9,48.2 -106.6,48.25 -109.7,48.5 -112.3,48.45 -114.3,48.35 -116.4,48.15 -117.6,47.6 -120.2,47.45 -121.7,47.95 -122.3,48.35`,`BNSF northern line, Bakken to Puget Sound`],"P4-P3 rail":[`-110.4,39.6 -108.6,39.25 -106.9,39.6 -105.3,39.7 -104.7,38.3 -104.1,37.0 -101.9,35.35 -98.7,33.9 -97.3,32.7 -96.4,31.2`,`Railways from Utah by Denver and Amarillo to Houston`],"P4-P1 rail":[`-104.2,42.1 -102.4,41.35 -100.5,41.1 -97.8,41.15 -95.9,41.35 -93.6,41.75 waterLevel`,`Union Pacific to Chicago, then CSX to the Hudson and Newark`],"P4-P2 rail":[`-104.2,42.1 -102.4,41.35 -100.5,41.1 -97.8,41.15 -95.9,41.35 -93.4,41.7`,`Union Pacific main line through Nebraska`],"P4-P5 rail":[`-112.3,41.3 -114.0,41.25 -115.9,40.8 -117.8,40.9 -119.5,39.7 -120.8,39.2 -121.6,38.6`,`Union Pacific Overland Route, Ogden to Sacramento`],"P3-P5 rail":[`-96.6,29.8 -98.6,29.5 -100.8,29.55 -102.8,30.2 -104.6,30.8 -106.3,31.95 -108.4,32.3 -110.8,32.35 -112.6,32.9 -114.5,32.85 -116.2,33.7 -117.2,34.0`,`Union Pacific Sunset Route, Houston to Los Angeles`],"P3-P1 rail":[`-89.6,30.45 -88.0,30.85 -86.0,30.75 -84.0,30.6 -82.0,30.7 -81.4,32.0 -80.1,33.6 -78.8,35.0 -77.7,36.6 -77.5,37.5`,`CSX from New Orleans by Jacksonville to Richmond`],"P1-P2 rail":[`-waterLevel -92.0,41.75`,`CSX from Newark along the lakes to Chicago`],"P1-P5 rail":[`-waterLevel -92.0,40.9 southernTranscon`,`CSX to Chicago, then BNSF to Los Angeles`],"US-Canada":[`-93.9,46.95 -95.2,47.75 -96.5,48.5 -97.6,49.2@neche -98.8,50.05 -100.2,51.05`,`Enbridge Mainline at Neche and Gretna, the largest crossing`],"P2-Canada":[`-85.4,42.0 -84.0,42.45 -82.55,42.95 -81.1,43.4 -79.9,43.55`,`Pipelines at Port Huron and Sarnia`],"P4-Western Canada":[`-111.3,47.4 -111.7,48.3 -112.0,49.1 -112.4,50.0 -113.0,51.0`,`Pipelines at Sweet Grass and Coutts`],"P5-Western Canada":[`-122.0,47.2 -122.05,48.1 -122.15,49.0 -121.9,50.0 -121.2,50.9`,`The Puget Sound pipeline at Sumas`],"P2-Mexico":[`-98.5,29.4 -99.0,28.5 -99.5,27.55 -100.0,26.6 -100.5,25.8`,`Railway at Laredo`],"P3-Canada":[`gulf strait -78.8,29.2 -76.6,32.0 -73.8,35.2 -71.2,38.2 -68.9,40.4 -67.4,42.2@maine -66.75,43.7 -66.2,44.95@saintJohn`,`East of Florida and past Cape Cod to Saint John`],"P3-Northwest Europe":[`gulf strait -78.5,29.0 -75.8,31.9 -71.8,34.9 -66.6,37.8 -61.6,39.9 -57.9,41.2 ~`,y6],"P3-Mediterranean":[`gulf strait -78.5,28.95 -76.9,30.2 -74.3,31.4 -70.3,32.9 -65.4,34.7 -60.8,35.8 ~`,y6],"P3-West Africa":[`gulf strait -78.7,28.85 -77.4,29.8 -75.2,30.5 -71.5,31.0 -67.5,31.3 -62.7,31.4 ~`,y6],"P3-Middle East":[`gulf strait -78.8,28.75 -77.7,29.6 -75.7,30.0 -72.3,30.1 -68.6,30.1 -63.1,30.0 ~`,`The Straits of Florida, then round Africa`],"P3-India":[`gulf strait -78.85,28.65 -77.8,29.45 -75.9,29.75 -72.4,29.6 -68.7,29.3 -63.5,29.0 ~`,`The Straits of Florida, then round Africa`],"P3-Singapore and Southeast Asia":[`gulf strait -78.9,28.55 -77.85,29.3 -76.0,29.5 -72.6,29.2 -68.8,28.65 -63.9,28.0 ~`,`The Straits of Florida, then round Africa`],"P3-Northeast Asia crude":[`gulf strait -78.95,28.45 -77.9,29.15 -76.2,29.3 -72.8,28.8 -69.0,28.0 -64.3,27.0 ~`,`The Straits of Florida, then round Africa: a full supertanker does not fit through the Panama Canal`],"P3-Other":[`gulf strait -78.95,28.35 -77.9,29.0 -76.3,29.1 -73.0,28.3 -69.0,27.0 -64.9,25.6 ~`,y6],"P3-Caribbean":[`gulf yucatan -84.7,20.1 -83.1,19.1 -81.3,18.1 -79.6,17.0 ~`,`The Yucatan Channel`],"P3-South America":[`gulf yucatan -84.9,20.0 -83.6,18.9 -81.8,17.6 ~`,`The Yucatan Channel`],"P3-Northeast Asia":[`gulf yucatan -85.0,19.9 -84.2,18.8 -83.2,17.7 ~`,v6],"P3-Central America":[`gulf yucatan -85.3,20.0 -85.2,18.9 -84.8,17.8 ~`,`The Yucatan Channel`],"P3-Mexico":[`-94.8,29.0 -94.95,28.1 -95.4,26.6 -96.1,24.8 -96.75,22.9 -97.1,21.1`,`Along the coast to Tuxpan`],"P1-Eastern Canada":[`harbor -73.05,39.5 -72.2,39.45 -70.9,39.8 -68.8,40.75 -67.4,42.2@maine -66.75,43.7 -66.2,44.95@saintJohn`,`Past Cape Cod to Saint John`],"P1-Northwest Europe":[`harbor -73.1,39.4 -72.1,39.3 -70.5,39.55 -68.0,40.2 -63.4,41.8 -57.4,43.4 ~`,`The usual lane over the North Atlantic`],"P1-Mediterranean":[`harbor -73.15,39.3 -72.0,39.05 -67.6,39.1 -58.9,39.1 ~`,`Towards Gibraltar`],"P1-West Africa":[`harbor -73.15,39.25 -72.1,38.85 -67.6,37.6 -60.2,36.4 ~`,`Over the Atlantic`],"P1-Middle East":[`harbor -73.15,39.22 -72.1,38.78 -67.7,37.2 -60.7,35.6 ~`,`Over the Atlantic`],"P1-India":[`harbor -73.15,39.2 -72.1,38.72 -67.8,36.8 -61.0,34.8 ~`,`Over the Atlantic`],"P1-Singapore and Southeast Asia":[`harbor -73.15,39.17 -72.2,38.65 -67.9,36.4 -61.3,34.0 ~`,`Over the Atlantic`],"P1-Other":[`harbor -73.15,39.12 -72.3,38.5 -68.3,35.6 -61.7,33.2 ~`,`Over the Atlantic`],"P1-South America":[`harbor -72.6,38.3 -70.2,34.0 -66.5,28.0 -64.8,25.0 ~`,`Over the open Atlantic, towards Brazil`],"P1-Caribbean":[`harbor -73.0,38.1 -72.0,33.0 -70.0,26.5 -68.3,20.6 -67.9,18.0 ~`,`The Mona Passage`],"P1-Northeast Asia":[`harbor -73.5,37.0 -73.3,32.0 -73.45,25.5 -73.95,20.6 -74.6,18.0 ~`,v6],"P1-Central America":[`harbor -73.6,37.0 -73.4,32.0 -73.5,25.5 -74.0,20.6 -75.4,18.0 ~`,`The Windward Passage`],"P1-Mexico":[`harbor -74.3,38.0 -74.8,36.8 -75.2,35.6 -76.1,34.5 -77.6,33.3 -79.2,32.0 -79.85,30.6 -79.7,28.8 -strait -92.0,25.0 -94.4,23.0 -96.3,21.5 -96.95,21.05`,`Down the coast and through the Straits of Florida`],"P5-Mexico":[`losAngeles -117.95,32.3 -117.7,31.1 -116.3,28.6 -114.2,26.1 -111.6,23.6 -108.9,21.6 -106.4,20.1 -104.8,19.2`,`Along Baja California to Manzanillo`],"P5-Central America":[`losAngeles -118.0,32.3 -117.9,31.1 -116.6,28.5 -114.4,25.6 -111.7,22.4 -109.0,19.7 -107.4,18.2 ~`,`Along the coast of Mexico`],"P5-Caribbean":[`losAngeles -118.4,31.2 -116.9,28.3 -114.5,24.6 -111.7,20.9 -109.2,17.7 ~`,v6],"P5-Northwest Europe":[`losAngeles -118.45,31.2 -117.0,28.3 -114.7,24.6 -112.0,20.9 -109.6,17.6 ~`,v6],"P5-Mediterranean":[`losAngeles -118.5,31.2 -117.1,28.3 -114.9,24.6 -112.3,20.9 -110.0,17.6 ~`,v6],"P5-West Africa":[`losAngeles -118.55,31.2 -117.2,28.3 -115.1,24.6 -112.6,20.9 -110.4,17.6 ~`,v6],"P5-South America":[`losAngeles -118.9,31.0 -118.0,27.6 -116.4,23.3 -114.6,19.0 -113.8,17.1 ~`,`Down the Pacific to Chile and Peru`],"P5-Other":[`losAngeles -118.25,32.55 -118.95,32.15 -120.2,31.95 -122.8,31.85 -126.0,31.7 -129.4,31.6 ~`,`Over the Pacific`],"P5-Middle East":[`losAngeles -118.3,32.6 -119.0,32.25 -120.2,32.2 -122.7,32.6 -126.2,33.2 -130.2,33.5 ~`,`Over the Pacific, by Singapore`],"P5-India":[`losAngeles -118.32,32.64 -119.05,32.32 -120.2,32.32 -122.6,32.95 -126.2,34.1 -130.9,34.9 ~`,`Over the Pacific, by Singapore`],"P5-Singapore and Southeast Asia":[`losAngeles -118.35,32.68 -119.1,32.4 -120.2,32.45 -122.5,33.3 -126.2,35.0 -131.6,36.3 ~`,`Over the Pacific`],"P5-Northeast Asia":[`losAngeles -118.38,32.72 -119.15,32.5 -120.2,32.6 -122.4,33.75 -126.2,36.3 -132.9,39.0 ~`,`The great circle to Japan and Korea`],"P2-Other":[`lakes`,`The Great Lakes and the St. Lawrence Seaway`]},x6=/^(P3-P2|P2-P3|P2-P1) marine|^P2-Other/,S6=/^(US-Canada|P2-Canada|P2-Mexico|P[45]-Western Canada)/,C6={P1:[-75.2,40.3],P2:[-89.6,40],P3:[-95.2,30.4],P4:[-105.2,41.4],P5:[-118.6,34.6],US:[-95.2,30.4]},w6={P5:[-129.4,31.6],P4:[-129.4,31.6],P1:[-61.7,33.2],P2:[-61.7,33.2],P3:[-64.9,25.6],US:[-64.9,25.6]},T6=e=>e.startsWith(`TR:`),E6=e=>e.replace(/^TR:/,``),eb=new Set,tb=new Map;function nb(e,t,n){if(n!==`trade`)return[n,...n===`other`?[`pipeline`,`rail`,`marine`]:[]].map(n=>`${e}-${t} ${n}`);let r=e===`US`&&!b6[`US-${t}`]?`P3`:e,i=`${r}-${t}`;return/^(P\d|US)$/.test(e)?[i,...t.endsWith(`Canada`)?[`${r}-Canada`,`${r}-Eastern Canada`,`${r}-Western Canada`]:[],...r===`P2`&&!t.endsWith(`Canada`)?[`P2-Other`]:[]]:[]}function rb(e,[t,n],r){let i=t.split(`|`).map((t,n)=>function(e,t,n){let r=t.split(/\s+/),i=[r[0]===`~`,r.at(-1)===`~`],a=[],o,s=(t,n)=>{for(let r of t){if(r===`^`&&(o=a.at(-1).at),r===`~`||r===`^`)continue;if(r.includes(`,`)){let[e,t]=r.split(`@`),[i,o]=e.split(`,`).map(Number);a.push({at:mn(i,o),gate:t?.replace(`-`,``),heading:t?.startsWith(`-`)?-n:n});continue}let t=r.startsWith(`-`),c=g6[t?r.slice(1):r];if(!c)throw Error(`The path "${e}" uses a stretch that does not exist: ${r}`);let l=c.split(` `);l.at(-1)===`~`&&(i[+!t]=!0),s(t?l.reverse():l,t?-1:1)}};s(r,1);let c=function(e){let t=sb(e,cb);for(let e=0;e<26;e++)t=t.map((e,n)=>{let r=t[n-1],i=t[n+1];return r&&i?[(r[0]+2*e[0]+i[0])/4,(r[1]+2*e[1]+i[1])/4]:e});return sb(t,cb)}(_o(a.map(({at:e})=>e),10)),l=ab(c),u=a.filter(({gate:e})=>e).map(({at:t,gate:n,heading:r})=>({name:n,km:l[ob(c,t)],heading:r,place:function(e,t){let n=_6[e]?.split(`, `);if(!n)return 0;let r=t.replace(/ (pipeline|marine|rail)/,``).replace(/ crude$/,``),i=t.endsWith(` crude`)?` crude`:``,a=r.indexOf(`-`),o=r.slice(0,a),s=r.slice(a+1),c=e===`harbor`&&s===`P1`||e===`losAngeles`&&s===`P5`?o:s;for(let e of[r,c+i,c])if(n.includes(e))return n.indexOf(e);return n.length}(n,e)})),d=l.at(-1),f=Math.max(250,.15*d),p=t=>({name:`${e}/${n}`,km:t,heading:1,place:0});return u.length?(u[0].km>f&&u.unshift({...p(0),name:`${e}/${n} start`}),d-u.at(-1).km>f&&u.push(p(d))):u.push(p(d/2)),{points:c,along:l,length:d,gates:u,open:i,spare:o?d-l[ob(c,o)]:0}}(e,t.trim(),n));r&&i.reverse();let a=x6.test(e)?`river`:/ (pipeline|rail)/.test(e)||S6.test(e)?`land`:`sea`;return{key:e,legs:r?i.map(ib):i,bed:a,basis:n,isKnown:!0}}function ib({points:e,length:t,gates:n,open:r,spare:i}){let a=[...e].reverse();return{points:a,along:ab(a),length:t,open:[r[1],r[0]],spare:-i,gates:n.map(e=>({...e,km:t-e.km,heading:-e.heading})).reverse()}}function ab(e){let t=new Float64Array(e.length);for(let n=1;n<e.length;n++)t[n]=t[n-1]+Math.hypot(e[n][0]-e[n-1][0],e[n][1]-e[n-1][1]);return t}function ob(e,[t,n]){let r=0,i=1/0;return e.forEach((e,a)=>{let o=(e[0]-t)**2+(e[1]-n)**2;o<i&&(i=o,r=a)}),r}function sb(e,t){let n=ab(e),r=n.at(-1),i=Math.max(2,Math.round(r/t)),a=[];for(let t=0,o=0;t<=i;t++){let s=r*t/i;for(;o<e.length-2&&n[o+1]<s;)o++;let c=Math.min(1,(s-n[o])/Math.max(n[o+1]-n[o],1e-9)),l=e[o],u=e[o+1];a.push([l[0]+(u[0]-l[0])*c,l[1]+(u[1]-l[1])*c])}return a}var cb=10;Object.entries(b6).map(([e,[,t]])=>({key:e,basis:t}));var lb=new Set([`flows`,`trade`,`tankers`]),ub=.05,db=3.4,fb=[`CHL`,`PER`,`ECU`],pb=`TR:South America`,mb=class{engine;inputs;lanes=[];version=0;drawn=0;placed=0;product;perKbd=0;unit=1;perShip=50;period=null;source=``;isPlaying=!1;isMoving=!1;stale=!0;seen=-1;hovered=``;stops;constructor(e,t){this.engine=e,this.inputs=t,this.product=t.get(`product`);let n=()=>{this.stale=!0};this.stops=[...[`product`,`network`,`scenario`,`playback`].map(e=>t.on(e,n)),e.on(`hover`,t=>{let n=t&&lb.has(t.layer)?t.id:``;n!==this.hovered&&(this.hovered=n,e.invalidate())})]}step(e){if(this.engine.stats.frames===this.seen)return this.isMoving;this.seen=this.engine.stats.frames,this.stale&&=(this.read(),!1);let{mix:t,scale:n,camera:r}=e,i=S3(this.product),a=this.inputs.get(`scenario`)?.alone??!1,o=Math.max(...this.lanes.map(e=>e.change?e.volume??0:0),ub),s=a?o/x3.change:i,c=x3.gap*s;this.unit=s,this.perKbd=C3(this.product,n,t)*i/s;let l=Math.max(K.largePorts,r.home().scale*1.2),u=_a(n,l),d=Math.min(t.flows+t.terminal,1),f=this.focus(),p=this.inputs.get(`pointed`),m=this.inputs.get(`selected`)?.kind===`flow`?2:1.4,h=e.shown(`scenario`)>0,g=!1,_=!1,v=(t,n,r,i,a)=>{let o=r-t[n];o!==0&&(t[n]=!e.animate||Math.abs(o)<=a?r:t[n]+o*(1-Math.exp(-e.dt/i)),g=!0,_||=n!==`lit`)};for(let t of this.lanes){let n=f?.(t)??!1,r=p?.kind===`flow`&&hb(t,p.id),i=this.isPlaying&&t.volume===null,o=t.volume!==null&&t.volume<ub||e.shown(t.layer)===0||(t.change?!h:a)?0:t.rank<10||t.change||n&&!i?1:i?0:d+(1-d)*u;v(t,`width`,t.volume??db*s,.28,.002*s),v(t,`shown`,o,.12,.004),v(t,`blank`,+(t.volume===null),.2,.01),v(t,`tone`,r?2:f?n?m:.2:1,.1,.01),v(t,`lit`,+(t.edge===this.hovered),.07,.01),t.room=(Math.max(t.width,s)+c)*t.shown}let y=this.lanes.some(({knots:e,corridor:t})=>e.length!==t.legs.length);return(_||y)&&(function(e){let t=new Map;for(let n of e)n.knots=n.corridor.legs.map(()=>[]),n.corridor.legs.forEach((e,r)=>{for(let i of e.gates){let e=t.get(i.name);e?e.push({strand:n,leg:r,gate:i}):t.set(i.name,[{strand:n,leg:r,gate:i}])}});for(let e of t.values()){e.sort((e,t)=>e.gate.place-t.gate.place||e.gate.heading-t.gate.heading||e.gate.heading*(e.strand.order-t.strand.order));let t=e.reduce((e,{strand:t})=>e+t.room,0)/2;for(let{strand:n,leg:r,gate:i}of e)n.knots[r].push(i.km,i.heading*(t-n.room/2)),t-=n.room}for(let{knots:t}of e)for(let e of t)C4(e)}(this.lanes),this.placed++),(g||y)&&this.drawn++,this.isMoving=g&&e.animate}dispose(){this.stops.forEach(e=>e())}totals(e){let t=this.isPlaying?null:this.inputs.get(`network`)?.nodes.find(({id:t})=>t===e),n=e=>{let t=Object.entries(e).filter(([,e])=>e),n=t.flatMap(([,e])=>typeof e.value==`number`?[e.value]:[]);return{known:n.length?n.reduce((e,t)=>e+t,0):null,missing:n.length?t.filter(([,e])=>typeof e.value!=`number`).map(([e])=>e):[]}};if(t)return{in:n({receipts:t.receipts,imports:t.imports}),out:n({shipments:t.shipments,exports:t.exports})};let r=t=>n(Object.fromEntries(this.lanes.filter(n=>!n.change&&n[t]===e).map(e=>[e.id,{value:e.volume}]))),i={in:r(`destination`),out:r(`origin`)};for(let e of[i.in,i.out])e.missing.length&&(e.missing=[`some markets`]);return i}focus(){let e=this.inputs.get(`selected`),t=e?.kind===`region`?e.id:this.inputs.get(`region`);if(e?.kind===`flow`)return t=>hb(t,e.id);if(!t||t===`US`||this.inputs.get(`scenario`)?.alone)return null;let n=/^P\d/.test(t)?t.slice(0,2):t;return e=>e.origin===n||e.destination===n}read(){let{inputs:e}=this,t=e.get(`network`),n=e.get(`playback`),r=e.get(`product`),i=this.lanes,a=new Map(r===this.product?i.map(e=>[e.id,e]):[]);this.product=r,this.isPlaying=n!==null;let o=n?function(e,t){let n=e.movements.map(n=>{let r=(t?.product===e.product?t.edges.filter(e=>e.origin===n.origin&&e.destination===n.destination&&e.mode!==`other`):[]).sort((e,t)=>(t.volume.value??0)-(e.volume.value??0))[0]?.mode,i=n.kind===`domestic`?r??xb(e.product):`trade`;return{..._b(e.product,i,n),wayName:n.kind===`domestic`?`All ways of transport together`:`Way of transport not published`,evidence:am(n.data_class),past:n}});return yb(n,({past:e})=>e.peak),n}(n.data,t):t?function(e){let t=e.edges.flatMap(t=>{let n={..._b(e.product,t.mode===`all`?`pipeline`:t.mode,t),wayName:t.mode_name,evidence:t.volume.value===null?`observed`:am(t.volume.data_class),volume:t.volume.value,facts:t};return t.destination===pb&&t.origin===`P3`?bb(n,t):[n]});return yb(t,({volume:e})=>e??0),t}(t):[];if(n){let{data:e,week:t}=n;for(let n of o)n.volume=Sb(n.past.values,e.month_of_week,t);this.period=e.months[e.month_of_week[Math.min(Math.round(t),e.month_of_week.length-1)]??-1]??null,this.source=`U.S. Energy Information Administration, Petroleum Supply Monthly`}else this.period=t?.period??null,this.source=t?.source??``;o.push(...function(e,t,n){let r=n?.product??``,i=e=>n?.nodes.find(t=>t.id===e)?.name??E6(e);return Object.entries(t?.movements??{}).flatMap(([n,{base:a,scenario:o}])=>{let s={base:a,scenario:o,word:t.word,isAlone:t.alone};if(s.base===null&&s.scenario===null)return[];let c=Math.abs((s.scenario??0)-(s.base??0));if(c<.05)return[];let l=e.filter(e=>hb(e,n)).sort((e,t)=>(t.volume??0)-(e.volume??0))[0],[u,d=`pipeline`]=Cb(n),[f,p]=u.split(`>`),m=l??_b(r,T6(f)||T6(p)?`trade`:d,{id:n,origin:f,destination:p,origin_name:i(f),destination_name:i(p)});return[{...m,id:`${n} scenario`,edge:n,evidence:`estimated`,volume:c,change:s,order:m.order+.5,rank:0,facts:null,past:null,knots:[],width:0,shown:0,tone:1,lit:0,blank:0}]})}(o,e.get(`scenario`),t)),this.perShip=n?function(e,t){let n=gb(t);return Math.max(E3([]),...e.months.map((e,t)=>E3(n.map(({past:e})=>e.values[t]??0))))}(n.data,o):E3(gb(o).map(({volume:e})=>e??0));let s=o.length===i.length;this.lanes=o.map((e,t)=>{let n=a.get(e.id);if(s&&=n!==void 0&&n===i[t]&&n.corridor===e.corridor,!n)return Object.assign(e,{width:e.volume??db*S3(r),blank:+(e.volume===null)});let{width:o,shown:c,tone:l,lit:u,blank:d,room:f,knots:p}=n;return Object.assign(n,e,{width:o,shown:c,tone:l,lit:u,blank:d,room:f,knots:n.corridor===e.corridor?p:[]})}),this.placed++,s||this.version++}};function hb({edge:e},t){if(e===t)return!0;let[n,r]=Cb(t),[i,a]=Cb(e);return n===i&&(!r||!a)}var gb=e=>e.filter(e=>e.corridor.bed===`sea`&&!e.change);function _b(e,t,n){return{id:n.id,edge:n.id,layer:T6(n.origin)||T6(n.destination)?`trade`:`flows`,origin:n.origin,destination:n.destination,originName:n.origin_name,destinationName:n.destination_name,way:t,wayName:``,evidence:`observed`,volume:null,rank:1/0,change:null,facts:null,past:null,corridor:function(e,t,n,r){let i=r===`CRUDE`||r===`TOTAL`,a=`${e}>${t} ${n}${i?` crude`:``}`,o=tb.get(a);return o||tb.set(a,o=function(e,t,n,r){let i=E6(e),a=E6(t);for(let[e,t,o]of[[i,a,!1],[a,i,!0]])for(let i of nb(e,t,n)){let e=r&&b6[`${i} crude`]||b6[i];if(e)return rb(i+(r&&b6[`${i} crude`]?` crude`:``),e,o)}return eb.add(`${e}>${t}:${n}`),function(e,t,n){let r=(e,t)=>mn(...C6[e]??w6[t]??w6.P3),i=r(e,t),a=r(t,e),o=a[0]-i[0],s=a[1]-i[1],c=[];for(let e=0;e<=24;e++){let t=e/24,n=.56*t*(1-t);c.push([i[0]+o*t+s*n,i[1]+s*t-o*n])}let l=sb(c,cb),u=ab(l);return{key:`${e}>${t} ${n} arc`,bed:`land`,basis:`No corridor is on file for this pair, so this is a plain arc`,isKnown:!1,legs:[{points:l,along:u,length:u.at(-1),gates:[],open:[!C6[e],!C6[t]],spare:0}]}}(i,a,n)}(e,t,n,i)),o}(n.origin,n.destination,t,e),order:vb.indexOf(t),room:0,knots:[],width:0,shown:0,tone:1,lit:0,blank:0}}var vb=[`pipeline`,`marine`,`trade`,`rail`,`other`];function yb(e,t){let n=new Map;for(let r of e)n.set(r.edge,(n.get(r.edge)??0)+t(r));let r=[...n].filter(([,e])=>e>0).sort((e,t)=>t[1]-e[1]).map(([e])=>e);for(let t of e){let e=r.indexOf(t.edge);t.rank=e<0?1/0:e}}function bb(e,{members:t,volume:{value:n}}){let r=t.filter(({id:e})=>fb.includes(e)).reduce((e,t)=>e+(t.value??0),0);return!n||r<=0||r>=n*.995?[n&&r>0?{...e,destinationName:`West Coast of South America`}:e]:[{...e,id:`${e.id} east`,volume:n-r,destinationName:`South America, east and north`,order:e.order},{...e,id:`${e.id} west`,volume:r,destinationName:`West Coast of South America`,order:e.order+.4}]}var xb=e=>/ETHANOL|BIO|RENEWABLE/.test(e)?`rail`:e===`RESID`?`marine`:`pipeline`;function Sb(e,t,n){let r=t.length-1,i=Math.min(Math.max(n,0),r),a=Math.floor(i),o=i-a,s=n=>{let i=t[Math.min(n,r)];return i==null?null:e[i]??null},c=s(a),l=s(a+1);return o===0?c:c===null||l===null?o<.5?c:l:c+(l-c)*o}function Cb(e){let t=e.lastIndexOf(`:`);return t<0||e.slice(t-2,t)===`TR`?[e]:[e.slice(0,t),e.slice(t+1)]}var wb=e=>e===null?`no data`:v(e,t6),Tb=3,Eb=(e,t)=>e.x0<t.x1+8&&e.x1+8>t.x0&&e.y0<t.y1+4&&e.y1+4>t.y0;function e8(e,{movements:{perKbd:t}},{seen:n,ribbons:r,names:i,area:a},o){let s=n.get(e)??[],c=e.width*t/2,l=Math.max(o.text.length,o.detail?.length??0)*6.7,u=o.detail?25:11,d=null,f=e.tone>1.5||e.change?1/0:110;for(let e=2;e<s.length-2;e++){let t=s[e],n=s[e-2],p=s[e+2],m=Math.atan((p.sy-n.sy)/(p.sx-n.sx||1e-6)),h=Math.cos(m),g=Math.sin(m),_=Math.abs(Math.sin(Math.atan2(t.sy-n.sy,t.sx-n.sx)-Math.atan2(p.sy-t.sy,p.sx-t.sx))),v=Math.abs(e-s.length/2)/s.length*90+160*_+34*Math.max(Math.abs(g)-.7,0);for(let e of[1,-1]){let s=e*(c+Tb+u/2),m=t.sx+g*s,_=t.sy-h*s,y=(Math.abs(h)*l+Math.abs(g)*u)/2,b=(Math.abs(g)*l+Math.abs(h)*u)/2;if(m-y<a.x0+10||m+y>a.x1-10||_-b<a.y0+10||_+b>a.y1-10)continue;let x={x0:m-y,x1:m+y,y0:_-b,y1:_+b};if(i.some(e=>Eb(e,x)))continue;let S=0;for(let t of[-.5,-.25,0,.25,.5]){let n=m+h*l*t+g*e*5,i=_+g*l*t-h*e*5;S+=r.under({x0:n-6,x1:n+6,y0:i-6,y1:i+6})}let C=v+14*S+(e<0?6:0);C>=f||(f=C,d={...o,kind:`flow`,x:t.x,y:t.y,along:Math.atan2(p.y-n.y,p.x-n.x)*180/Math.PI,lift:e>0?c+Tb:-c-Tb-u})}}return d?[d]:[]}var t8=(e,t,n)=>[...n.seen.keys()].filter(t=>t.change&&t.layer===e).flatMap(e=>{let{base:r,scenario:i,word:a=`Scenario`,isAlone:o}=e.change,s=T6(e.origin)?e.originName:T6(e.destination)?e.destinationName:void 0;return e8(e,t,n,{id:`${e.id} label`,text:`${O((i??0)-(r??0),t6)} ${t6}`,detail:o?s:a,priority:W.value-20,strong:e.tone>1.5})});function n8(e,t,n){let r=e.mix.flows>.5;return[...[...n.seen.keys()].filter(e=>e.layer===`flows`&&!e.change&&(e.tone>1.2||r&&e.rank<10&&e.tone>.9)).flatMap(e=>e8(e,t,n,{id:e.id,text:wb(e.volume),detail:e.tone>1.5?e.wayName:void 0,priority:W.asset+95-Math.min(e.rank,90),strong:e.tone>1.5})),...t8(`flows`,t,n),...r&&!n.isAlone?i8(t):[]]}var r8=mn(-82.1,36.8);function i8({movements:e}){return[`P1`,`P2`,`P3`,`P4`,`P5`].flatMap(t=>{let{name:n,at:r}=Tp[t],[i,a]=t===`P1`?r8:r,o=e.totals(t);if(o.in.known===null&&o.out.known===null)return[];let s=(o.out.known??0)>(o.in.known??0),[c,l]=s?[o.out,o.in]:[o.in,o.out],u=s?`in`:`out`,d=[...c.missing,...l.missing],f=`${t6} ${s?`out`:`in`}, ${l.known===null?`no data ${u}`:`${h(l.known,t6)} ${u}`}${d.length?`
${d.join(` and `)} not reported`:``}`;return[{id:`total ${t}`,kind:`value`,text:`${n}
${h(c.known,t6)}`,detail:f,x:i,y:a,priority:W.value,to:1.3}]})}var a8=84,o8=5,s8=15,c8=.02;function l8(e,t,n){let{camera:r,scale:i}=e,{movements:a}=t,o=a6(a.product),s=new Map,c=[...n.names],l=[],u=Math.max(...a.lanes.map(e=>e.change?0:e.volume??0),0),d=Math.max(c8*u*Math.min(1,(r.home().scale/i)**1.5),.5);for(let[e,t]of n.seen){let n=e.layer===`trade`;if(e.change||e.tone<1.5&&e.volume!==null&&e.volume<d*(e.tone>1.2?.2:1)||!n&&e.corridor.bed!==`sea`)continue;let r=n?T6(e.destination):e.origin===`P3`||e.destination===`P5`,a=r?[...t].reverse():t;if(!n){let{points:t}=e.corridor.legs[r?e.corridor.legs.length-1:0],n=r?t.at(-1):t[0];if(Math.hypot(a[0].x-n[0],a[0].y-n[1])*i<60)continue}let o=r?e.destinationName:e.originName,c=`${e.corridor.key} ${o}`,l=s.get(c)??{id:c,name:o,isTrade:n,volume:0,tone:0,seen:a};s.set(c,Object.assign(l,{[r?`out`:`in`]:e,volume:Math.max(l.volume,e.volume??0),tone:Math.max(l.tone,e.tone)}))}let f=[],p=(e,t)=>Math.hypot(e.seen[0].sx-t.seen[0].sx,e.seen[0].sy-t.seen[0].sy)<a8;for(let e of[...s.values()].filter(({tone:e})=>e>.6)){let t=f.filter(t=>t.some(t=>p(e,t)));for(let e of t)f.splice(f.indexOf(e),1);f.push([...t.flat(),e])}let m=f.flat().flatMap(e=>e.isTrade?[e.name]:[]),g=new Set(m.filter((e,t)=>m.indexOf(e)!==t));for(let e of f)e.sort((e,t)=>t.volume-e.volume);return f.sort((e,t)=>t[0].volume-e[0].volume),f.forEach((e,t)=>{let i=e[0],a=e.length===1&&i.isTrade,s=a?d8(i,o,g):function(e,t){let n=[],r=e[0].id,i=Math.max(...e.map(({volume:e})=>e)),a=(e,a,o)=>{o.sort((e,t)=>(t.lane.volume??0)-(e.lane.volume??0));let s=o.filter(({exit:e,lane:t})=>t.volume===null&&e.tone<=1.5),c=s.length>2,l=o.filter((e,t)=>e.exit.tone>1.5||(e.lane.volume===null?!c:t<o8&&e.lane.volume>.03*i)),u=o.filter(e=>!l.includes(e)&&e.lane.volume!==null),d=u.reduce((e,{lane:t})=>e+t.volume,0);if(!l.length&&!c)return;let f=e=>(e===null?`no data`:h(e,t6)).padStart(5,`\xA0`);n.push({id:`${r} ${a}`,kind:`note`,text:`${e}, ${t6}`,width:e.length*5.2+40});for(let{exit:e,lane:r,name:i}of l){let o=u8(i,r,t);n.push({id:`${e.id} ${a}`,kind:`asset`,text:`${f(r.volume)}  ${o}`,width:o.length*5.4+50,isStrong:e.tone>1.5})}c&&n.push({id:`${r} ${a} empty`,kind:`note`,text:`no data  ${new Set(s.map(({name:e})=>e)).size} markets`,width:110}),d>.05*i&&n.push({id:`${r} ${a} rest`,kind:`note`,text:`${f(d)}  ${u.length} smaller`,width:100})},o=t=>e.flatMap(e=>e.isTrade&&e[t]?[{exit:e,lane:e[t],name:e.name}]:[]);return a(`Exports`,`out`,o(`out`)),a(`Imports`,`in`,o(`in`)),a(`Along the coast`,`coast`,e.filter(e=>!e.isTrade).flatMap(e=>{let{out:t,in:n,name:r}=e,i=t?.volume===null&&n?.volume===null;return[...t?[{exit:e,lane:t,name:`${i?`to and from`:`to`} ${r}`}]:[],...n&&!i?[{exit:e,lane:n,name:`from ${r}`}]:[]]})),n}(e,g),u=Math.max(...s.map(({width:e})=>e)),d=a?28:s.length*s8,f=_8(e,u,d,n,c);if(!f)return;c.push(f,...f.line);let p=a&&f.side===`left`?`right`:`left`,m=p===`right`?f.x1:f.x0,_=f.line.length?[f.tip.x,f.tip.y]:void 0,v=r.groundAt(m,f.y0+(a?d:s8)/2,-1.2*U.uRelief.value)??[i.seen[0].x,i.seen[0].y];s.forEach(({width:e,isStrong:n,...r},i)=>l.push({...r,x:v[0],y:v[1],align:p,leader:i?void 0:_,lift:a?0:-i*s8,priority:W.asset+98-Math.min(t*6,60)-i,strong:n}))}),[...l,...t8(`trade`,t,n)]}var u8=(e,t,n)=>n.has(e)?T6(t.destination)?`${e}, from ${t.originName}`:`${e}, to ${t.destinationName}`:e;function d8({id:e,name:t,out:n,in:r,tone:i},a,o){let s=u8(t,n??r,o),c=[[`Exports`,n?.volume],[`Imports`,r?.volume]].filter(e=>typeof e[1]==`number`),l=Math.max(...c.map(([,e])=>e),0),u=c.filter(([,e])=>e>=.1*l).map(([e,t],n)=>`${n?e.toLowerCase():e} ${wb(t)}`).join(`, `)||`${n&&r?`Trade`:n?`Exports`:`Imports`}: no data`;return[{id:e,kind:`asset`,text:s,detail:u,mark:a,width:Math.max(s.length*5.6+13,u.length*6.05)+7,isStrong:i>1.5}]}var f8=13,p8=50,m8=({x0:e,y0:t,x1:n,y1:r},{sx:i,sy:a})=>Math.hypot(Math.max(e-i,0,i-n),Math.max(t-a,0,a-r));function h8(e,t){let n=t[0],r=1/0;for(let i of t){let t=m8(e,i);t<r&&(r=t,n=i)}return n}function g8(e,{sx:t,sy:n}){let[r,i]=Te(e,[t,n])??[t,n],a=Math.ceil(Math.hypot(t-r,n-i)/8);return Array.from({length:a},(e,o)=>{let s=r+(t-r)*(o+1)/a,c=i+(n-i)*(o+1)/a;return{x0:s,y0:c,x1:s,y1:c}})}function _8(e,t,n,{ribbons:r,land:i,area:a},o){let{seen:s}=e[0],c=n>30?2:4,l=a.x0+10,u=a.x1-10-t,d=a.y0+10,f=a.y1-10-n,p=(e,t,n)=>Math.min(Math.max(e,t),n),m=e.flatMap(e=>e.seen),h=m.filter(({rest:e})=>e>p8),g=null,_=u>l&&f>d?1/0:0;for(let e=0;e<Math.min(s.length,100)&&e*c<_;e+=2){let{sx:a,sy:v}=s[e];for(let s=9;s<170&&e*c+.8*s<_;s+=8){let y=p(v-n/2,d,f),b=v-s-n,x=v+s,S=[[a+s,y,`right`],[a-s-t,y,`left`],...[b,x].flatMap(e=>[[p(a-t/2,l,u),e,a>u+t/2?`left`:`right`],[p(a-t,l,u),e,`left`],[p(a,l,u),e,`right`]])];for(let[a,p,v]of S){if(a<l||a>u||p<d||p>f)continue;let y={x0:a,y0:p,x1:a+t,y1:p+n},b=e*c+.8*s+9*r.under({...y,x0:a-3,x1:y.x1+3})+.7*i.under(y);if(b>=_||o.some(e=>Eb(y,e)))continue;let x=h8(y,h.length?h:m),S=m8(y,h8(y,m))>f8?g8(y,x):[];S.some(e=>o.some(t=>Eb(e,t)))||(_=b,g={...y,side:v,tip:x,line:S})}}}return g}var v8=150,y8=110,b8=80,x8={size:.35,lag:2.2},S8=e=>e.corridor.legs.reduce((e,{length:t})=>e+t,0),C8=class{ships=[];sailed=0;man(e,t,n){let r=new Map;for(let e of this.ships)e.isLeaving||r.set(e.lane.id,[...r.get(e.lane.id)??[],e]);this.ships=this.ships.filter(({isLeaving:e})=>e&&n);for(let i of[...e].sort((e,t)=>e.rank-t.rank)){let e=i.corridor.bed===`land`||i.change?0:e6(i.volume,t),a=r.get(i.id)??[],o=S8(i);r.delete(i.id);let s=a.length===e&&a[0]?.long===o;for(let t=0;t<e;t++){let r=a[t];if(r&&s){r.lane=i,this.ships.push(r);continue}let c={lane:i,number:t,seed:r?.seed??T8(`${i.id} ${t}`),km:0,size:r?.size??+!n,long:o,seat:o*(1-(t+.5)/e)-this.sailed,shift:0,lag:0,isLeaving:!1};for(;c.seat+this.sailed<-w8(o);)c.seat+=o;if(this.settle(c,o),r&&n){let e=r.km-c.km;Math.abs(e)<o/2?Object.assign(c,{lag:e,km:r.km}):c.size=0}this.ships.push(c)}if(n&&!s)for(let t of a.slice(e))this.ships.push(Object.assign(t,{isLeaving:!0}))}if(n)for(let e of r.values())for(let t of e)this.ships.push(Object.assign(t,{isLeaving:!0}))}sail(e,t){this.sailed+=e;let n=!1;for(let e of this.ships){let r=S8(e.lane),i=+!e.isLeaving;e.lag&&=Math.abs(e.lag)<.5?0:e.lag*Math.exp(-t/x8.lag),e.km=e.seat+e.shift+e.lag+this.sailed,e.isLeaving||this.settle(e,r),e.size=i>e.size?Math.min(e.size+t/x8.size,1):Math.max(e.size-t/x8.size,i),(e.size!==i||e.lag)&&(n=!0)}return this.ships=this.ships.filter(e=>!e.isLeaving||e.size>0),n}settle(e,t){let n=w8(t),r=()=>e.seat+e.shift+e.lag+this.sailed;if((e.km!==0||e.shift!==0)&&r()<=t-n)return;for(;r()>t-n;)e.seat-=t;let i=this.ships.flatMap(t=>{if(t===e||t.isLeaving)return[];if(t.lane===e.lane)return[t.km];let n=function(e,t){let n=`${e.corridor.key} ${e.destination}|${t.corridor.key} ${t.destination}`,r=E8.get(n);if(r===void 0){let i=ex(e),a=[...ex(t)].filter(([e])=>i.has(e)),o=a.map(([e])=>i.get(e)),s=a.map(([,e])=>e);r=a.length?{ours:Math.min(...o),theirs:Math.min(...s),wide:Math.max(...s)-Math.min(...s)}:null,E8.set(n,r)}return r}(e.lane,t.lane);return n&&t.km<n.theirs+n.wide+b8?[t.km-n.theirs+n.ours]:[]}),a=(e.seed-.5)*.4*n,o=e.seat+e.lag+this.sailed,s=a,c=-1/0;for(let e=0;e<=12;e++){let t=e===0?a:((e-.5)/12-.5)*n,r=Math.min(y8,...i.map(e=>Math.abs(e-o-t)))-.12*Math.abs(t-a);r>c&&(c=r,s=t)}e.shift=s,e.km=o+s}},w8=e=>Math.min(v8,e*.1);function T8(e){let t=0x811c9dc5;for(let n=0;n<e.length;n++)t=Math.imul(t^e.charCodeAt(n),16777619);return((t^t>>>15)>>>0)/2**32}var E8=new Map;function ex(e){let t=new Map,n=0;for(let r of e.corridor.legs){for(let{name:e,heading:i,km:a}of r.gates)t.set(`${e} ${i}`,n+a);n+=r.length}return t}var tx=4.2,nx=[0,30],rx=[20,90],ix=90,ax=e=>23*(e/.36)**.3/e,ox=[[`tankerSmall`,.86],[`tankerSmall`,1],[`tankerMedium`,1.18]],sx=[[`tankerMedium`,.96],[`tankerMedium`,1.1],[`tankerLarge`,1.32]],cx=[`barges`,.8],lx={product:`#c4e4e9`,crude:`#efd2bd`},ux=class{model;batch;ships=[];constructor(e){this.model=e,this.batch=new Co(e,ix)}},dx=class{sea;id=`tankers`;object=new ga;convoy=new C8;squadrons=[`tankerSmall`,`tankerMedium`,`tankerLarge`,`barges`].map(e=>new ux(e));marks=new pa(180,{casing:1.5});marked=[];manned=``;constructor(e){this.sea=e,this.object.add(...this.squadrons.map(({batch:e})=>e.object),this.marks.object)}get perShip(){return this.sea.movements.perShip}update(e){let{movements:t}=this.sea,{convoy:n}=this;t.step(e);let r=`${t.version} ${t.perShip} ${t.lanes.map(({volume:e})=>e)}`;r!==this.manned&&(this.manned=r,n.man(t.lanes,t.perShip,e.animate));let i=n.sail(e.animate?tx*e.dt/e.scale:0,e.dt),a=t.product===`CRUDE`||t.product===`TOTAL`,o=e.shown(this.id),{hex:s}=e.mix,c=_a(e.scale,K.largePorts);for(let{ships:e}of this.squadrons)e.length=0;this.marked=[];for(let t of n.ships){let{lane:n}=t,r=n.corridor.bed===`river`,i=this.placeOf(t,e);if(!i)continue;let o=i.grow*t.size*fx(.4,.9,n.shown)*fx(.3,.8,n.tone)*(r?c:1);if(o<.02)continue;let[l,u]=r?cx:(a?sx:ox)[Math.floor(t.seed*3)%3];s>0&&this.sail(this.squadrons.find(e=>e.model===l),t,i,u*o*ax(e.scale)/ao(e.scale),e),s<1&&this.mark(t,i,u,o,e)}for(let{batch:t,ships:n}of this.squadrons)t.count=n.length,t.update(e,o*s);this.marks.count=this.marked.length,this.marks.update(e,o*(1-s));let l=this.squadrons.some(({ships:e})=>e.length)||this.marked.length>0;return i||l&&e.animate}pick(e,t,n){for(let{batch:r,ships:i}of n.mix.hex>.5?this.squadrons:[]){let a=i[r.pick(e,t,n)];if(a)return this.hitOf(a,n)}let r=n.mix.hex>.5?null:this.marks.pick(e,t,n);return r&&this.marked[r.index]?this.hitOf(this.marked[r.index],n):null}card({id:e}){let{movements:t}=this.sea,{ships:n}=this.convoy,r=n.filter(({lane:t,isLeaving:n})=>t.edge===e&&!n),i=r[0]?.lane;if(!i)return null;let a=i.corridor.bed===`river`,o=a?`barge tow`:`ship`,s=`${h(t.perShip*1e3,`b/d`)} b/d`,c=i.facts?i.facts.volume.value:i.volume;return{title:p6(i),subtitle:a?`Barge tow`:`Tanker`,evidence:`illustrative`,note:`Illustrative. Not a real vessel. One ${o} for each ${s} on this lane.`,rows:[{name:`Volume on this lane`,value:c===null?`no data`:v(c,t6),detail:`Reported by EIA`},{name:a?`Barge tows drawn`:`Ships drawn`,value:String(r.length)},{name:`Path drawn`,value:i.corridor.basis}],period:t.period?C(t.period):void 0,source:t.source||void 0,ref:i.facts?.volume.ref??void 0}}dispose(){for(let{batch:e}of this.squadrons)e.dispose();this.marks.dispose(),this.object.clear(),this.sea.release?.()}placeOf(e,t){let{lane:n}=e,{movements:{perKbd:r}}=this.sea,{scale:i,bounds:[a,o,s,c]}=t,l=ax(i)*.45,{km:u}=e,d=0;if(u<=0||u>=S8(n))return null;for(;u>n.corridor.legs[d].length;)u-=n.corridor.legs[d++].length;let{length:f,open:p}=n.corridor.legs[d],m=function(e,t,n){return Math.min(...[e,t].map((e,t)=>{let[r,i]=n[t]?rx:nx;return fx(r,i,e)}))}(u*i,(f-u)*i,p);if(m<=0)return null;let h=o6(n,d,Math.min(u+l,f),t,r),g=o6(n,d,Math.max(u-l,0),t,r),_=(h.x+g.x)/2,v=(h.y+g.y)/2;return _<a||_>s||v<o||v>c?null:{x:_,y:v,angle:Math.atan2(h.y-g.y,h.x-g.x),grow:m}}sail(e,t,n,r,i){e.ships.length>=ix||(e.batch.set(e.ships.length,{x:n.x,y:n.y,ground:this.groundOf(t,n,i),size:r,turn:n.angle,fill:.85,lamps:.9}),e.ships.push(t))}mark(e,t,n,r,i){let{camera:a}=i,o=a.screenOf(t.x,t.y,0),s=a.screenOf(t.x+Math.cos(t.angle),t.y+Math.sin(t.angle),0);this.marks.set(this.marked.length,{shape:`hull`,x:t.x,y:t.y,ground:this.groundOf(e,t,i),size:11.5*n,stretch:.32,turn:Math.atan2(o.y-s.y,s.x-o.x)-Math.PI/2,fill:this.sea.movements.product===`CRUDE`?lx.crude:lx.product,outline:`#0b1a21`,width:1,opacity:r}),this.marked.push(e)}groundOf({lane:e},{x:t,y:n},{scale:r}){let{carpet:i}=this.sea,a=ao(r)*.05,o=1.2/r;return e.corridor.bed===`sea`?{z0:gi+a*.22+o,z1:gi+a*.22+o}:{z0:i.heightAt(t,n,0)+a+o,z1:i.heightAt(t,n,1)+a+o}}hitOf(e,t){let n=this.placeOf(e,t);return n&&{kind:`flow`,layer:this.id,id:e.lane.edge,x:n.x,y:n.y,distance:0}}},fx=(e,t,n)=>{let r=Math.min(1,Math.max(0,(n-e)/(t-e)));return r*r*(3-2*r)},px=({engine:e,world:t,inputs:n})=>{let r=function(e){let t=y4(e.coarse,null,4,3),n=y4(e.fine,e.coarse,3,1),r=new Uint16Array(g4*_4*2);for(let e=0;e<g4*_4;e++)r[e*2]=mt.toHalfFloat(t[e]),r[e*2+1]=mt.toHalfFloat(n[e]);let i=new wa(r,g4,_4,gr,ro);return i.minFilter=i.magFilter=ca,i.needsUpdate=!0,{texture:i,heightAt(e,r,i){let a=Math.min(Math.max((e-G.x0)/h4,0),g4-1.001),o=Math.min(Math.max((r-G.y0)/h4,0),_4-1.001),s=Math.floor(a),c=Math.floor(o),l=a-s,u=o-c,d=c*g4+s,f=e=>(e[d]*(1-l)+e[d+1]*l)*(1-u)+(e[d+g4]*(1-l)+e[d+g4+1]*l)*u;return f(t)*(1-i)+f(n)*i}}}(t),i=new mb(e,n),a=0,o={movements:i,carpet:r,names:t=>_3(e.labels,t,r),again:()=>e.invalidate(),release:()=>{--a||(i.dispose(),r.texture.dispose())}},s=[new c6(`flows`,o,n8),new c6(`trade`,o,l8),new dx(o)];return a=s.length,s},mx=[{id:`corpus-christi`,name:`Corpus Christi`,lon:-97.47,lat:27.82,km:30},{id:`san-antonio`,name:`San Antonio and Three Rivers`,lon:-98.15,lat:29,km:70},{id:`houston`,name:`Houston and Texas City`,lon:-95.1,lat:29.5,km:85},{id:`port-arthur`,name:`Beaumont and Port Arthur`,lon:-93.99,lat:29.95,km:58},{id:`lake-charles`,name:`Lake Charles`,lon:-93.3,lat:30.19,km:30},{id:`baton-rouge`,name:`Baton Rouge`,lon:-91.35,lat:30.49,km:50},{id:`new-orleans`,name:`New Orleans`,lon:-90.25,lat:30,km:45},{id:`pascagoula`,name:`Pascagoula and Mobile`,lon:-88.27,lat:30.55,km:42},{id:`shreveport`,name:`Shreveport`,lon:-93.6,lat:32.62,km:35},{id:`south-arkansas`,name:`South Arkansas`,lon:-92.69,lat:33.28,km:25},{id:`panhandle`,name:`Texas Panhandle`,lon:-101.62,lat:35.82,km:40},{id:`chicago`,name:`Chicago`,lon:-87.85,lat:41.57,km:45},{id:`toledo-detroit`,name:`Toledo and Detroit`,lon:-83.35,lat:41.95,km:50},{id:`twin-cities`,name:`Twin Cities`,lon:-93.02,lat:44.81,km:25},{id:`tulsa`,name:`Tulsa`,lon:-96.01,lat:36.13,km:20},{id:`southern-oklahoma`,name:`Ardmore and Wynnewood`,lon:-97.13,lat:34.42,km:35},{id:`philadelphia`,name:`Philadelphia and New Jersey`,lon:-74.95,lat:40.1,km:95},{id:`western-pennsylvania`,name:`Western Pennsylvania`,lon:-78.88,lat:41.9,km:35},{id:`billings`,name:`Billings`,lon:-108.58,lat:45.74,km:30},{id:`salt-lake-city`,name:`Salt Lake City`,lon:-111.91,lat:40.84,km:25},{id:`denver`,name:`Denver`,lon:-104.95,lat:39.8,km:25},{id:`puget-sound`,name:`Puget Sound`,lon:-122.55,lat:48.1,km:105},{id:`san-francisco-bay`,name:`San Francisco Bay`,lon:-122.25,lat:38,km:40},{id:`los-angeles`,name:`Los Angeles`,lon:-118.28,lat:33.85,km:40},{id:`bakersfield`,name:`Bakersfield`,lon:-119.15,lat:35.28,km:45},{id:`north-slope`,name:`North Slope`,lon:-149,lat:70.29,km:45}],hx=`centre:`,gx=e=>e.startsWith(hx);function _x(e,t,n){let r=(n.lat-t)*111.2,i=(n.lon-e)*111.3*Math.cos((t+n.lat)/2*(Math.PI/180));return Math.hypot(r,i)}function vx(e,t=()=>!0){let n=new Map,r=new Map(xx(e).map((t,n)=>[e[n],t]));for(let t of e){let e=mx.find(e=>_x(t.lon,t.lat,e)<=e.km)??t,r=n.get(e);r?r.push(t):n.set(e,[t])}return[...n].map(([e,n])=>{let i=[...n].sort((e,t)=>t.capacity_bcd-e.capacity_bcd||(e.id<t.id?-1:1)),a=i.length===1,o=i.map(({lon:e,lat:t})=>q(e,t)),s=i.map(e=>e.capacity_bcd+1),c=s.reduce((e,t)=>e+t,0),l=[0,1].map(e=>o.reduce((t,n,r)=>t+n[e]*s[r],0)/c);return t(...l)||(l=o.reduce((e,t)=>Math.hypot(t[0]-l[0],t[1]-l[1])<Math.hypot(e[0]-l[0],e[1]-l[1])?t:e)),{id:a?i[0].id:hx+e.id,name:a?r.get(i[0]):e.name,members:i,capacity:i.reduce((e,t)=>e+t.capacity_bcd,0),idle:i.reduce((e,t)=>e+t.idle_bcd,0),x:l[0],y:l[1]}}).sort((e,t)=>t.capacity-e.capacity||(e.id<t.id?-1:1))}var yx=e=>e.capacity_bcd>0,bx=`American Refining.BP.Big West.Buckeye.CHS.CPI.CVR.Calcasieu.Calumet.Cenovus.Chevron.Citgo.ConocoPhillips.CountryMark.Cross Oil.Delek.Enterprise.Equistar.Ergon.Excel Paralubes.ExxonMobil.Flint Hills.Foreland.Goodway.HF Sinclair.Hartree.Hilcorp.Hunt.Kern Oil.Kinder Morgan.Lazarus.Magellan.Marathon.Monroe.Motiva.Next Wave.PBF.Par.Pemex.Petro Star.Petromax.Phillips 66.Placid.San Joaquin.Shell.Silver Eagle.Suncor.Talley Asphalt.Targa.Texas International Terminals.TotalEnergies.Trecora.United.Valero.Vertex.WRB.World Oil`.split(`.`);function xx(e){let t=e.map(e=>function(e){let t=e.replace(/ \(.*\)$/,``),n=bx.find(e=>t.startsWith(`${e} `));return n?t.slice(n.length+1):t}(e.name));return e.map((e,n)=>{let r=t[n];return mx.some(e=>e.name===r)||t.some((e,t)=>t!==n&&(e.startsWith(r)||r.startsWith(e)))?e.name.replace(/ \(.*\)$/,``):r})}var Sx=760;function Cx(e,t,n){if(!n)return{percent:t?.[e]??null,week:null};let{data:r,week:i}=n,a=r.utilization.find(t=>t.id===e)?.values,o=Math.floor(i),s=a?.[o]??null,c=a?.[o+1]??s,l=r.dates[Math.round(i)];return{percent:s===null||c===null?null:s+(c-s)*(i-o),week:l?p(l):null}}var wx=.62,Tx=55;function Ex({percent:e}){if(e===null)return wx;let t=Math.min(1,Math.max(0,(e-Tx)/41));return e<=0?0:.26+.74*t**1.4}var e5=({members:e},t)=>e.reduce((e,n)=>e+n.capacity_bcd*Math.min(1,t[n.id]??0),0);function t5(e,t){if(!e)return()=>1;if(e>.995)return()=>0;let n=0;return({unit:r})=>r===`crude`&&t>1?Math.min(1,Math.max(0,(1-e)*t-n++)):1-e}function n5({status:e,report:t,closed:n=null}){if(e===`unknown`&&!n)return null;let{publisher:r=null,published:i=null,url:a=null}=t?.source??{},o=n!==null||e===`shutdown`&&/^closed\b/i.test(t?.text??``);return{state:o||e===`unknown`?`shutdown`:e,isClosed:o,month:n,text:t?.text??null,publisher:r,published:i,url:a}}function r5({members:e},t){let n=e.filter(e=>t.get(e.id)?.isClosed),r=n.length?e.filter(e=>!n.includes(e)):e;return{capacity:r.reduce((e,t)=>e+t.capacity_bcd,0),refineries:r.filter(yx).length,closed:n}}function i5({members:e,capacity:t},n){let r=e=>n.get(e.id)?.state===`shutdown`;return t<=0?+!!e.every(r):Math.min(1,e.reduce((e,t)=>e+(r(t)?t.capacity_bcd:t.idle_bcd),0)/t)}var a5=`\xA0`,o5=(e,t)=>`${h(e,``,0)}${a5}${t}`,s5=e=>e>=1e6?`${h(e/1e6,``,1)}${a5}MMb/d`:o5(e,`b/d`),c5={normal:`Running normally`,partial:`Partly shut`,shutdown:`Shut`},l5=({month:e,published:t})=>e?`Closed ${C(`${e}-01`)}`:t?`Closed by ${C(t)}`:`Closed`,u5=[{id:`crude`,name:`Crude distillation`,unit:`b/d`},{id:`vacuum`,name:`Vacuum distillation`,unit:`b/sd`},{id:`coking`,name:`Coking`,unit:`b/sd`},{id:`visbreaking`,name:`Visbreaking`,unit:`b/sd`},{id:`catalytic_cracking`,name:`Catalytic cracking`,unit:`b/sd`},{id:`hydrocracking`,name:`Hydrocracking`,unit:`b/sd`},{id:`desulfurization`,name:`Desulfurization`,unit:`b/sd`},{id:`reforming`,name:`Catalytic reforming`,unit:`b/sd`},{id:`alkylation`,name:`Alkylation`,unit:`b/sd`},{id:`isomerization`,name:`Isomerization`,unit:`b/sd`},{id:`aromatics`,name:`Aromatics`,unit:`b/sd`},{id:`lubricants`,name:`Lubricants`,unit:`b/sd`},{id:`asphalt`,name:`Asphalt`,unit:`b/sd`},{id:`hydrogen`,name:`Hydrogen`,unit:`MMcf/d`},{id:`sulfur`,name:`Sulfur recovery`,unit:`short tons/d`}],d5=[`coking`,`catalytic_cracking`,`hydrocracking`];function f5(e,t){return(t===`crude`?e.capacity_bcd:t===`hydrogen`?e.hydrogen_mmcfd:t===`sulfur`?e.sulfur_std:e.units_bsd[t])||null}var p5=(e,{id:t,unit:n})=>{let r=f5(e,t);return r===null?`no data`:o5(r,n)};function m5(e,{percent:t,week:n},r){return{name:`Utilization, ${nm(e)?Tp[e].name:e}`,value:t===null?`no data`:`${h(t,`%`)}%`,detail:`${n?`Week of ${n}. `:``}Figure of the whole region${r?`, and the brightness of its lamps`:``}. EIA reports none for single plants.`}}var h5=26,g5=31,_5=4,v5=6.1,y5=6;function b5(e){let t=0;for(let n of[-1,1]){let r=[];for(let i of e.filter(e=>e.side===n).sort((e,t)=>n*(t.sx-e.sx))){let e=n>0?i.sx-4:i.sx-14-i.wide,a=n>0?i.sx+14+i.wide:i.sx+4;i.row=Math.max(-1,...r.filter(t=>t.x0<a&&t.x1>e).map(e=>e.row))+1,r.push({x0:e,x1:a,row:i.row}),t=Math.max(t,i.row+1)}}return t}var x5=[{units:[`crude`],model:`skyColumns`,each:430,most:5,size:1.06},{units:[`coking`],model:`skyDrums`,each:150,most:3,size:.98},{units:[`catalytic_cracking`],model:`skyCracker`,each:260,most:3,size:1},{units:[`vacuum`,`visbreaking`],model:`skyWaist`,each:900,most:1,size:.92},{units:[`desulfurization`,`hydrocracking`,`reforming`,`lubricants`],model:`skyReactors`,each:1100,most:3,size:.84},{units:[`alkylation`,`isomerization`,`aromatics`],model:`skySpheres`,each:160,most:2,size:.8}];function S5(e){let t=0x811c9dc5;for(let n=0;n<e.length;n++)t=Math.imul(t^e.charCodeAt(n),16777619);return()=>{t=t+0x6d2b79f5|0;let e=Math.imul(t^t>>>15,1|t);return(((e=e+Math.imul(e^e>>>7,61|e)^e)^e>>>14)>>>0)/4294967296}}var C5=.87,w5=.52,T5=.045,E5=.012;function e7(e,t,n,r){let i=[];for(let r of e){let e=r.wide*t,a=r.deep*t,o=i.at(-1);if(e>n)return null;o&&o.wide+E5+e<=n?(o.blocks.push(r),o.wide+=E5+e,o.deep=Math.max(o.deep,a)):i.push({blocks:[r],wide:e,deep:a})}return i.reduce((e,t)=>e+t.deep,(i.length-1)*E5)<=r?i:null}var t7=.06;function n7(e){return e.length>1?[]:ot(e[0]).parts.filter(e=>!e.between||e.between[0]>0).map(({between:e,...t})=>({...t,z:(t.z??0)+(t.model===`flare`?0:t7)}))}var r7=1e-7,i7=K.fullPlans*.87,a7=K.fullPlans*1.15;function o7(e){let t=new Map;for(let n of e)for(let{model:e}of n)t.set(e,(t.get(e)??0)+1);return t}var s7=class{object=new Ei;batches=[];sites;change={x:0,y:0,ground:{z0:0,z1:0},size:1,shift:[0,0,0]};constructor(e){let t=new Map([...o7(e.map(({small:e})=>e))].map(([e,t])=>[e,this.batch(e,t)]));this.sites=e.map(({turn:e,small:n})=>({small:this.picture(n,e,t),full:null,turn:e,x:0,y:0,z0:0,z1:0,size:0,bold:1,look:``}))}*complete(e){let t=new Map,n=[];for(let[n,r]of o7(e))t.set(n,this.batch(n,r)),yield;for(let[r,i]of e.entries())n.push(this.picture(i,this.sites[r].turn,t,{from:K.fullPlans})),r%12==11&&(yield);this.sites.forEach((e,t)=>{for(let{batch:t,index:n}of e.small.slots)t.set(n,{to:K.fullPlans});Object.assign(e,{full:n[t],look:``})})}batch(e,t){let n=new Co(e,t);return this.batches.push(n),this.object.add(n.object),n}picture(e,t,n,r={}){let i=Math.cos(t),a=Math.sin(t);return{slots:e.map(e=>{let o=n.get(e.model),s=o.count,{x:c,y:l,z:u=0,turn:d=0,stretch:f,fill:p}=e;return o.set(s,{x:0,y:0,ground:{z0:0,z1:0},size:r7,turn:t+d,...r,...f!==void 0&&{stretch:f},...p!==void 0&&{fill:p}}),{part:e,batch:o,index:s,dx:c*i-l*a,dy:c*a+l*i,dz:u}}),extent:function(e){let t={wide:0,deep:0,high:0};for(let{model:n,x:r,y:i,z:a=0,size:o,stretch:s=1}of e){if(n===`flare`)continue;let[e,c]=ht[n].plot;t.wide=Math.max(t.wide,Math.abs(r)+e*o*s),t.deep=Math.max(t.deep,Math.abs(i)+c*o),t.high=Math.max(t.high,a+rt(n).height*o)}return t}(e),out:!0}}place(e,t,n,r,i,a){let o=this.sites[e],{small:s,full:c}=o,l=ao(a)*a,u=function(e){let t=Math.min(1,Math.max(0,(e-70)/100));return 1+.3*(1-t*t*(3-2*t))}(i*l);if(i<=0&&o.size===0)return;let d=i>0&&(a<a7||!c),f=i>0&&a>i7;d!==s.out&&(!c||f!==c.out)&&Math.abs(u-o.bold)<.003&&Math.abs(i-o.size)*l<.06&&Math.hypot(t-o.x,n-o.y)*a<.06&&r.z0===o.z0&&r.z1===o.z1||(Object.assign(o,{x:t,y:n,z0:r.z0,z1:r.z1,size:Math.max(i,0),bold:u}),this.put(s,o,d,1),c&&this.put(c,o,f,u))}put(e,{x:t,y:n,z0:r,z1:i,size:a},o,s){if(!o&&e.out)return;e.out=!o;let{change:c}=this,l=o?a:r7;c.x=t,c.y=n,c.ground.z0=r,c.ground.z1=i;for(let{part:t,batch:n,index:r,dx:i,dy:a,dz:o}of e.slots)c.size=t.size*l*(t.unit?s:1),c.shift[0]=i*l,c.shift[1]=a*l,c.shift[2]=o*l,n.set(r,c)}dress(e,t,n){let r=this.sites[e],i=[t.lamps,t.still,t.alarm,t.highlight].map(e=>e.toFixed(3)).join();i!==r.look&&(r.look=i,[r.small,r.full].forEach((e,r)=>{if(e)for(let{part:i,batch:a,index:o}of e.slots)a.set(o,{lamps:t.lamps*n[r](i),alarm:i.beacon?t.alarm:0,highlight:i.model===`flare`?0:t.highlight})}))}update(e,t){let n=!1;for(let r of this.batches)r.update(e,t)&&(n=!0);return n}pick(e,t,{camera:n,scale:r,detail:i}){let a=ao(r)/2,o=U.uRelief.value,s=-1,c=0;return this.sites.forEach((l,u)=>{let{x:d,y:f,z0:p,z1:m,size:h}=l;if(h<=0)return;let g=es(n,e,t,d,f,(p+(m-p)*i)*o,h*a*.86,h*a*this.shownOf(l,r).high*.85);g<c&&(c=g,s=u)}),s<0?null:{plant:s,distance:c}}shownOf({small:e,full:t},n){return n<K.fullPlans||!t?e.extent:t.extent}coverOf(e,{x:t,y:n,z0:r,z1:i,size:a},{camera:o,scale:s,detail:c}){let l=this.sites[e],{turn:u}=l,d=ao(s)/2*a,f=(r+(i-r)*c)*U.uRelief.value,p=o.screenOf(t,n,f),{wide:m,deep:h,high:g}=this.shownOf(l,s),_=Math.cos(u),v=Math.sin(u),y=0,b=p.y-o.screenOf(t,n,f+g*d).y,x=0;for(let[e,r]of[[m,h],[m,-h],[-m,h],[-m,-h]]){let i=o.screenOf(t+(e*_-r*v)*d,n+(e*v+r*_)*d,f);y=Math.max(y,Math.abs(i.x-p.x)),b=Math.max(b,p.y-i.y),x=Math.max(x,i.y-p.y)}return[y,b,x]}topOf(e,t,n){let{full:r,x:i,y:a,size:o,bold:s}=this.sites[e],c=ao(n)/2*o,l=r?.slots.filter(({part:e})=>e.unit===t)??[];if(!l.length||!o)return null;let{part:u,dx:d,dy:f,dz:p}=l.reduce((e,t)=>t.part.size>e.part.size?t:e);return{x:i+d*c,y:a+f*c,z:(p+rt(u.model).height*u.size*s)*c}}dispose(){for(let e of this.batches)e.dispose();this.object.clear()}},c7=8,l7={power:1.5,plates:.34,under:.2},u7={power:.4,plates:.06,under:.2},d7=e=>e>=1?0:(.62*Math.exp(-e*e*9)+.38*Math.exp(-e*e*2.6))*(1-e*e)**2,f7=`
${rn}
attribute vec2 corner;
attribute vec4 aAt, aLight;
uniform vec2 uCss, uInside;
uniform float uShown;
varying vec2 vAt;
flat varying vec4 vLight; // strength, share that the plant covers, light inside it, 1 for a plant on plates

void main() {
  float far = smoothstep(0.55, 1.15, distance(aAt.xy, uFocus) / uReach);
  vLight = vec4(aLight.y * uShown * (1.0 - far * 0.85), aLight.z, aLight.w > 0.0 ? uInside.x : uInside.y, step(1e-6, aLight.w));
  vAt = corner * clamp(0.89 + 0.08 * log(max(vLight.x, 1e-3)), 0.3, 1.0); // The same rule as in \`seen\`.
  vec3 world = vec3(aAt.xy + vAt * aLight.x, (mix(aAt.z, aAt.w, uDetail) + aLight.w) * uRelief);
  vec4 eye = viewMatrix * vec4(world, 1.0);
  gl_Position = projectionMatrix * eye;
  // A few pixels nearer, in depth only: steps between tiles do not cut the light, mountains do. Raised to the plates it needs
  // less of that, and must have less: it would else lie on the roofs of the tanks.
  float perKm = projectionMatrix[1][1] * uCss.y * 0.5 / -eye.z, close = eye.z + max(5.0 - aLight.w * perKm, 1.2) / perKm;
  gl_Position.z = (projectionMatrix[2][2] * close + projectionMatrix[3][2]) / -close * gl_Position.w;
  if (vLight.x < 0.004) gl_Position = vec4(0.0, 0.0, 2.0, 1.0);
}`,p7=`
${rn}
uniform vec3 uWarm;
uniform float uPower;
varying vec2 vAt;
flat varying vec4 vLight;

void main() {
  float r = length(vAt), d = r * r;
  if (d > 1.0) discard;
  float light = (0.62 * exp(-d * 9.0) + 0.38 * exp(-d * 2.6)) * (1.0 - d) * (1.0 - d) * vLight.x;
  // The plant has lamps of its own, so most of this light starts at its edge. Around plates it rises slowly, or a bright ring would show.
  light *= mix(vLight.z, 1.0 - 0.05 * vLight.w, smoothstep((0.4 + 0.15 * vLight.w) * vLight.y, (1.1 + 0.3 * vLight.w) * vLight.y, r));
  // A little grain hides the steps between dark tones.
  gl_FragColor = vec4(uWarm * light * uPower + (hash2(gl_FragCoord.xy) - 0.5) * 0.006 * step(0.004, light), 1.0);
}`,m7=class{capacity;object=new ga;data;buffer;geometry=new ia;uniforms={...U,uCss:{value:new gt(1,1)},uShown:{value:1},uWarm:{value:new R().setStyle(`#ffa84c`,`srgb-linear`)}};materials;used=0;isStale=!0;constructor(e){this.capacity=e,this.object.renderOrder=Object.keys(wo).indexOf(`pipelines`)-.4,this.data=new Float32Array(Math.max(e,1)*c7),this.buffer=new uo(this.data,c7,1).setUsage(un);let{geometry:t,uniforms:n}=this;t.setAttribute(`corner`,new dt(new Float32Array([-1,-1,1,-1,1,1,-1,1]),2)),t.setIndex(new dt(new Uint16Array([0,1,2,0,2,3]),1)),t.setAttribute(`aAt`,new fn(this.buffer,4,0)),t.setAttribute(`aLight`,new fn(this.buffer,4,4)),this.materials=[{...l7,src:208},{...u7,src:201}].map(({power:e,plates:t,under:r,src:i})=>new ge({uniforms:{...n,uPower:{value:e},uInside:{value:new gt(t,r)}},vertexShader:f7,fragmentShader:p7,transparent:!0,depthWrite:!1,blending:5,blendSrc:i,blendDst:201,blendSrcAlpha:200,blendDstAlpha:201})),this.materials.forEach((e,n)=>{let r=new hn(t,e);r.frustumCulled=!1,r.renderOrder=n,this.object.add(r)})}start(){this.used=0,this.isStale=!0}add(e,t,{z0:n,z1:r},i,a,o,s=0){if(this.used>=this.capacity||a<=0)return;let{data:c}=this,l=this.used++*c7;c[l]=e,c[l+1]=t,c[l+2]=n,c[l+3]=r,c[l+4]=i,c[l+5]=a,c[l+6]=o/i,c[l+7]=s}finish(e=2.6){let{data:t,used:n}=this,r=new Float32Array(n);for(let e=0;e<n;e++)for(let i=0;i<n;i++){if(e===i)continue;let n=e*c7,a=i*c7,o=t[n]-t[a],s=t[n+1]-t[a+1],c=t[a+4],l=o*o+s*s;l<c*c&&(r[e]+=t[a+5]*d7(Math.sqrt(l)/c))}for(let i=0;i<n;i++)t[i*c7+5]/=1+e*r[i]}update({camera:e},t){this.object.visible=t>.004&&this.used>0,this.object.visible&&(this.uniforms.uCss.value.set(e.width,e.height),this.uniforms.uShown.value=t,this.isStale&&(this.isStale=!1,this.geometry.instanceCount=this.used,this.buffer.clearUpdateRanges(),this.buffer.addUpdateRange(0,this.used*c7),this.buffer.needsUpdate=!0))}dispose(){this.geometry.dispose(),this.materials.forEach(e=>e.dispose())}},h7=.86,g7=4.5,_7=`#cfd6da`,v7=({capacity:e})=>Math.max(h7*Math.sqrt(e/1e3),g7),y7=({scale:e,mix:t})=>Math.min(1.5,Math.max(.74,.74+.3*Math.log2(e/.36)))*(1-.5*t.fundamentals),b7={normal:{shape:`disc`,fill:`#4fa36b`,size:7},partial:{shape:`disc`,fill:`#e0a33a`,level:.5,size:9},shutdown:{shape:`cross`,fill:`#d4605a`,width:2,size:9}},x7=class{things;grounds;object=new Ei;symbols;states;rank=[];order;isRaised=!1;constructor(e,t){this.things=e,this.grounds=t,this.order=e.map((e,t)=>t).sort((t,n)=>e[n].capacity-e[t].capacity||t-n),this.symbols=new pa(e.length,{casing:1.6}),this.states=new pa(e.length,{casing:1.6,order:1}),this.object.add(this.symbols.object,this.states.object),this.order.forEach((n,r)=>{let{x:i,y:a,members:o,from:s}=e[n];this.rank[n]=r,this.symbols.set(r,{shape:`disc`,x:i,y:a,ground:t[n],size:v7(e[n]),fill:_7,fillOpacity:.2,outline:_7,width:1.2,...s>0&&{from:s},...o.length>1&&{to:K.largeRefineries*1.12}})})}set(e,t){this.symbols.set(this.rank[e],{gap:Math.min(t.idle,1),highlight:t.highlight,alarm:t.alarm})}report(e){this.states.count=0,this.things.forEach(({id:t,x:n,y:r,from:i,members:a},o)=>{let s=a.length===1&&e.get(t);s&&this.states.set(this.states.count,{...b7[s.state],x:n,y:r,ground:this.grounds[o],...i>0&&{from:i}})})}update(e,t,n){let{fundamentals:r}=e.mix,i=Math.max(U.uRelief.value,.001);return n&&(r>0||this.isRaised)&&(this.isRaised=r>0,this.order.forEach((t,r)=>{let{x:a,y:o}=this.things[t],s=n(a,o,e)/i;this.symbols.set(r,{ground:this.isRaised?{z0:s,z1:s}:this.grounds[t]})})),this.states.update(e,t*(1-r)),this.symbols.update(e,t*(1-.35*r),y7(e))}radiusOf(e,t){return v7(this.things[e])*y7(t)/2}pick(e,t,n){let r=this.symbols.pick(e,t,n);return r&&{thing:this.order[r.index],distance:r.distance}}dispose(){this.symbols.dispose(),this.states.dispose()}},S7=7,C7=28,w7=24,T7=.14,E7=80,e9=.9,t9=.02,n9=4;function r9(e,t,n,r,i,a){a.dx=e[t]+(n[r]-e[t])*i,a.dy=e[t+1]+(n[r+1]-e[t+1])*i,a.z0=e[t+2]+(n[r+2]-e[t+2])*i,a.z1=e[t+3]+(n[r+3]-e[t+3])*i}var i9=class{bodies;site;dx=0;dy=0;z0=0;z1=0;rungs=[];ladder;constructor(e,t,n,r,i){this.bodies=e,this.site=i,this.ladder=new o9(t,n,r);let a=new Float64Array(e.length*2),o=e.map(({x:e,y:t})=>i.ground(e,t));for(let t=this.ladder.scales.length-1;t>=0;t--){this.settle(a,this.ladder.scales[t]);let n=this.rungs[t]=new Float32Array(e.length*n9);e.forEach(({x:e,y:t},r)=>{let s=a[r*2],c=a[r*2+1],{z0:l,z1:u}=s||c?i.ground(e+s,t+c):o[r];n.set([s,c,l,u],r*n9)})}}read(e,t){let{rung:n,t:r}=this.ladder.find(t),i=this.rungs[n];return r9(i,e*n9,this.rungs[n+1]??i,e*n9,r,this),this}beside(e,t,n){let{bodies:r,ladder:i,site:{kmAt:a,isFree:o,ground:s}}=this,{x:c,y:l}=r[e],u=Math.min(i.find(n).rung+1,this.rungs.length-1),d=new Float32Array((u+1)*n9),f=this.rungs[u][e*n9],p=this.rungs[u][e*n9+1];for(let n=u;n>=0;n--){let u=i.scales[n],m=a(u)/2*e9,h=t*m,g=r.flatMap((t,r)=>{let i=r===e?0:t.sizeAt(u);return i>t9?[{x:t.x+this.rungs[n][r*n9]-c,y:t.y+this.rungs[n][r*n9+1]-l,need:i*m+h}]:[]}),_=(e,t)=>g.every(n=>Math.hypot(e-n.x,t-n.y)>=n.need*.985)&&(!o||o(c+e,l+t,u));if(_(f*.98,p*.98))f*=.98,p*=.98;else{let e=1/0,t=f,n=p;for(let r=0;r<26&&e===1/0;r++)for(let i=0;i<24;i++){let a=r*h*.25,o=i*Math.PI/12,s=Math.cos(o)*a,c=Math.sin(o)*a,l=Math.hypot(s-f,c-p);l<e&&_(s,c)&&(e=l,t=s,n=c)}f=t,p=n}let{z0:v,z1:y}=s(c+f,l+p);d.set([f,p,v,y],n*n9)}return new a9(d,i)}settle(e,t){let{bodies:n,site:{kmAt:r,isFree:i}}=this,a=n.length,o=r(t)/2*e9,s=n.map(e=>e.sizeAt(t)),c=[],l=new Set;for(let e=0;e<a;e++)if(s[e]>t9){for(let t=0;t<e;t++)if(s[t]>t9){let r=n[e],i=n[t],a=r.x-i.x,u=r.y-i.y,d=((s[e]+s[t])*2.2+3)*o;a*a+u*u<d*d&&(c.push(e,t),l.add(e).add(t))}}for(let t=0;t<a;t++)s[t]>t9&&!l.has(t)&&(e[t*2]=e[t*2+1]=0);let u=[...l],d=i&&((e,n)=>!i(e,n,t)),f=()=>{let t=0;for(let r=0;r<c.length;r+=2){let i=c[r],a=c[r+1],l=n[i],u=n[a],d=s[i],f=s[a],p=(d+f)*o,m=l.x+e[i*2]-u.x-e[a*2],h=l.y+e[i*2+1]-u.y-e[a*2+1],g=m*m+h*h;if(g>=p*p)continue;let _=Math.sqrt(g);_<1e-6?(m=Math.cos(i*2.4+a),h=Math.sin(i*2.4+a)):(m/=_,h/=_);let v=f*f/(d*d+f*f),y=p-_;t=Math.max(t,y/o),e[i*2]+=m*y*v,e[i*2+1]+=h*y*v,e[a*2]-=m*y*(1-v),e[a*2+1]-=h*y*(1-v)}return t},p=()=>{if(d)for(let t of u){let{x:r,y:i}=n[t];for(let n=0;n<9&&d(r+e[t*2],i+e[t*2+1]);n++)e[t*2]*=.75,e[t*2+1]*=.75}};for(let t=0;t<w7;t++){let n=T7*(1-t/w7)**2;for(let t of u)e[t*2]*=1-n,e[t*2+1]*=1-n;f(),t%3==0&&p()}for(let e=0;e<E7&&f()>.004;e++);for(let t of u)e[t*2]**2+e[t*2+1]**2<(.004*o)**2&&(e[t*2]=e[t*2+1]=0)}},a9=class{path;ladder;dx=0;dy=0;z0=0;z1=0;constructor(e,t){this.path=e,this.ladder=t}read(e){let{path:t}=this,n=t.length/n9-1,{rung:r,t:i}=this.ladder.find(e);return r9(t,Math.min(r,n)*n9,t,Math.min(r+1,n)*n9,i,this),this}},o9=class{scales=[];rung=0;t=0;constructor(e,t,[n,r]){for(let i=Math.log2(e);this.scales.push(2**i),!(2**i>=t);i+=i<Math.log2(n)-1e-9||i>=Math.log2(r)?1/S7:1/C7);}find(e){let{scales:t}=this,n=0,r=t.length-1;for(;r-n>1;){let i=n+r>>1;t[i]<=e?n=i:r=i}return this.rung=n,this.t=r>n?Math.min(1,Math.max(0,Math.log(e/t[n])/Math.log(t[r]/t[n]))):0,this}},s9=({coarse:e},t,n)=>{let r=e.at(t,n);return r>=0&&!e.isWater(r)},c9=.1,l9=42,u9=[K.largeRefineries*.86,K.allRefineries*1.16],d9=400,f9=40,p9=e=>{let t=Math.min(1,Math.max(0,Math.log(d9/Math.max(e,1))/Math.log(d9/f9)));return K.largeRefineries*(K.allRefineries/K.largeRefineries)**t},m9=e=>Math.max(e.capacity_bcd,12e3),h9=class{things;plants;layout;spot={x:0,y:0,dx:0,dy:0,z0:0,z1:0,size:0,grown:0};chosen=new Map;constructor(e,t){let n=(e,n)=>s9(t,e,n),r=xx(e),i=vx(e,n).filter(e=>e.members.length>1),a=new Map(i.flatMap(({members:t},n)=>t.map(t=>[t,e.length+n])));this.plants=e.length,this.things=[...e.map((e,t)=>{let[n,i]=q(e.lon,e.lat),o=e.capacity_bcd/1e3,s=a.get(e)??-1;return{id:e.id,name:r[t],capacity:e.capacity_bcd,idle:e.idle_bcd,members:[e],refineries:+!!yx(e),region:e.region,x:n,y:i,full:fo(o),centre:s,from:s<0?0:p9(o)}}),...i.map(({id:e,name:t,capacity:n,idle:r,members:i,x:a,y:o})=>({id:e,name:t,capacity:n,idle:r,members:i,refineries:i.filter(yx).length,region:i[0].region,x:a,y:o,full:io(n/1e3),centre:-1,from:0}))],this.layout=new i9(this.things.map((e,t)=>({x:e.x,y:e.y,sizeAt:n=>e.full*this.grownAt(t,n)})),c9,l9,u9,{kmAt:aa,ground:(e,n)=>t.ground(e,n),isFree:(e,r,i)=>i<2.8?n(e,r):!t.fine.isWater(Math.max(t.fine.at(e,r),0))})}grownAt(e,t){let{from:n,members:r}=this.things[e];if(e<this.plants)return n?_a(t,n):1;let i=0,a=0;for(let e of r){let n=m9(e);a+=n,i+=n*(1-_a(t,p9(e.capacity_bcd/1e3)))}return i<.002*a?0:Math.sqrt(i/a)}choose(e){if(e>=this.plants||e<0||this.things[e].centre<0||this.chosen.has(e))return;let{full:t,from:n}=this.things[e],r=n*1.15;this.chosen.set(e,{path:this.layout.beside(e,t,r),until:r,weight:0})}ease(e,t){let n=!1;for(let[r,i]of this.chosen){let a=+(r===e),o=t/.35,s=i.weight;i.weight=Math.abs(a-s)<=o?a:s+Math.sign(a-s)*o,i.weight!==a&&(n=!0),!i.weight&&!a&&this.chosen.delete(r)}return n}at(e,t){let{spot:n,layout:r}=this,i=this.things[e],a=this.chosen.get(e),o=this.grownAt(e,t),{dx:s,dy:c,z0:l,z1:u}=r.read(e,t);if(n.dx=s,n.dy=c,n.z0=l,n.z1=u,a&&t<a.until){let e=a.path.read(t),r=a.weight*a.weight*(3-2*a.weight),i=o>.02?r:1;n.dx+=(e.dx-s)*i,n.dy+=(e.dy-c)*i,n.z0+=(e.z0-l)*i,n.z1+=(e.z1-u)*i,o=Math.max(o,r)}return n.x=i.x+n.dx,n.y=i.y+n.dy,n.grown=o,n.size=o<=.02?0:i.full*o*aa(t)/ao(t),n}},g9=e=>e.map(e=>e.filter(e=>e.unit===`crude`).length),_9=class{context;id=`refineries`;object=new ga;town=null;tethers=new ve(160,-1);glow=new m7(200);stops;selected=-1;hovered=``;lit=new Set;lamps=[];still=[];lost=[];reports=new Map;inView=[];names=[];seen=``;version=0;constructor(e){this.context=e;let{engine:t,inputs:n}=e,r=()=>this.mark(),i=()=>this.light();this.object.add(this.tethers.object,this.glow.object),this.stops=[n.on(`refineries`,e=>{this.clear(),e&&this.build(e.refineries,e.total_bcd,e.source)}),n.on(`runs`,i),n.on(`playback`,i),n.on(`scenario`,i),n.on(`selected`,r),n.on(`pointed`,r),t.on(`hover`,e=>{let t=e?.layer===this.id?e.id:``;t!==this.hovered&&(this.hovered=t,this.mark())})]}get stands(){return this.town?.stands??null}build(e,t,n){let{world:r}=this.context,i=new h9(e,r),{things:a}=i,o=a.map(({id:e,members:t})=>function(e,t){let n=function(e,t){let n=S5(e),r=function(e){let t={crude:0};for(let{capacity_bcd:n,units_bsd:r}of e){t.crude+=n/1e3;for(let[e,n]of Object.entries(r))t[e]=(t[e]??0)+n/1e3}return t}(t),i=r.crude,a=x5.flatMap(({units:e,model:t,each:n,most:i,size:a})=>{let o=e.reduce((e,t)=>e+(r[t]??0),0),s=o>0?Math.min(i,Math.max(1,Math.round(o/n))):0,[c,l]=ht[t].plot;return Array.from({length:s},()=>({unit:e[0],model:t,size:a,wide:2*c*a,deep:2*l*a}))}).slice(0,Math.max(3,Math.round(3+i/130))),o=a.filter(e=>e.model!==`skyReactors`&&e.model!==`skySpheres`),s=a.filter(e=>!o.includes(e)),c=e=>e.map(e=>({b:e,at:n()})).sort((e,t)=>e.at-t.at).map(({b:e})=>e),l=Math.min(9,Math.max(2,Math.round(1.6+i/230))),u=C5-2*C5*(1-(l>6?.34:l>3?.3:.27)),d=.825-u,f=.9500000000000001,p=.62,m=e7([...c(o),...c(s)],p,d,f);for(;!m;)m=e7([...c(o),...c(s)],p*=.965,d,f);let h=2*w5/1.4,g=Sa*h,_=[{model:`skyBase`,x:0,y:0,z:0,size:h,stretch:C5/w5}],v=(f-m.reduce((e,t)=>e+t.deep,(m.length-1)*E5))/m.length,y=.47500000000000003;for(let e of m){let t=(d-e.wide)/e.blocks.length,n=u+t/2;for(let r of e.blocks){let i=r.wide*p;_.push({model:r.model,unit:r.unit,x:n+i/2,y:y-e.deep/2-v/2,z:g,size:r.size*p}),n+=i+E5+t}y-=e.deep+E5+v}let b=u+C5-T5,x=Math.sqrt(b*f/l),S=Math.max(1,Math.round(b/x)),C=Math.ceil(l/S),w=Math.min(b/S,f/C),T=[`tank`,`coneTank`,`tank`,`domeTank`],E=Math.floor(n()*4);for(let e=0;e<S*C;e++){let t=-.825+b/S*(e%S+.5),r=.47500000000000003-f/C*(Math.floor(e/S)+.5);_.push({model:T[(e+E)%4],x:t,y:r,z:g,size:w*.5/.7,turn:Math.floor(n()*4)*Math.PI/2,fill:.4+.5*n()})}let D=i>1500?3:i>600?2:1,O=Math.min(.56,1.25*p);for(let e=0;e<D;e++)_.push({model:`flare`,x:u+d*((e+.3+.4*n())/D),y:.65,size:O*(1-.12*e)});let ee=_.find(e=>e.model===`skyColumns`)??_[1];ee.beacon=!0;let k=n()<.5?1:-1;return _.map(e=>({...e,x:k*e.x}))}(e,t);if(t.length>1){let t=S5(`${e}/turn`);return{turn:(t()<.5?1:-1)*(.1+.16*t()),small:n}}let r=S5(e);return{turn:-(r()<.5?1:-1)*(.3+.35*r()),small:n}}(e,t)),s=new s7(o),c=a.map(({x:e,y:t})=>r.ground(e,t)),l=new x7(a,c);this.object.add(s.object,l.object);let u={stands:i,things:a,grounds:c,fleet:s,marks:l,total:t,source:n,byId:new Map(a.map((e,t)=>[e.id,t])),names:new Map(a.map(e=>[e.id,e.name])),trains:{small:g9(o.map(e=>e.small)),full:[]},rest:null};u.rest=v9(u),this.town=u,this.light(),this.mark();let d=()=>{this.town===u&&u.rest&&(this.goOn(b9),setTimeout(d,x9))};setTimeout(d,y9)}goOn(e){let{town:t}=this,n=performance.now()+e;for(;t?.rest&&performance.now()<n;)t.rest.next().done&&(t.rest=null,this.dress(),this.context.engine.invalidate())}clear(){this.town&&(this.town.fleet.dispose(),this.town.marks.dispose(),this.object.remove(this.town.fleet.object,this.town.marks.object),this.town=null,this.lost=this.still=this.lamps=[],this.selected=-1,this.lit.clear(),this.inView=[],this.names=[])}light(){let{inputs:e,engine:t}=this.context,n=e.get(`scenario`)?.outages,r=e.get(`runs`),i=e.get(`playback`);if(!this.town)return;let{things:a,marks:o}=this.town,s=new Map,c=function(e,t){let n=t?.data.dates[Math.round(t.week)]?.slice(0,7),r=new Map;for(let i of e){let e=n5(i);e&&(!t||e.month&&n&&n>e.month)&&r.set(i.id,e)}return r}(e.get(`refineries`)?.refineries??[],i),l=[this.lost,this.still,this.lamps,[...this.reports.keys()]].flat();this.reports=c,this.lost=a.map(e=>function(e,t){if(!t)return 0;let n=e5(e,t);return e.capacity>0?Math.min(1,n/e.capacity):Math.min(1,t[e.id]??0)}(e,n)),this.still=a.map(e=>i5(e,c)),this.lamps=a.map(({region:e})=>(s.has(e)||s.set(e,Math.round(Ex(Cx(e,r,i))*100)/100),s.get(e)));let u=[this.lost,this.still,this.lamps,[...c.keys()]].flat();u.length===l.length&&u.every((e,t)=>e===l[t])||(o.report(c),this.dress(),t.invalidate())}mark(){let{inputs:e,engine:t}=this.context;if(!this.town)return;let{byId:n,stands:r}=this.town,i=t=>{let r=e.get(t);return r?.kind===`refinery`?n.get(r.id)??-1:-1};this.selected=i(`selected`),this.lit=new Set([this.selected,i(`pointed`),n.get(this.hovered)??-1].filter(e=>e>=0)),r.choose(this.selected),this.dress(),t.invalidate()}dress(){let{things:e,fleet:t,marks:n,trains:r}=this.town;e.forEach((e,i)=>{let a=this.lost[i],o=this.still[i],s=i===this.selected?1:this.lit.has(i)?.7:0,c=t5(o,r.full[i]??0);t.dress(i,{lamps:this.lamps[i]*(1-a),still:o,alarm:+(a>0),highlight:s},[t5(o,r.small[i]),e=>T9*c(e)]),n.set(i,{idle:o+a,highlight:s,alarm:+(a>0)})}),this.version++}update(e){if(!this.town)return!1;let{stands:t,fleet:n,marks:r}=this.town,i=e.shown(this.id),a=i*e.mix.hex;a>0&&e.scale>K.fullPlans*.8&&this.goOn(1/0);let o=t.ease(this.selected,e.animate?e.dt:1);o&&this.version++,n.object.visible=a>0;let{x:s,y:c,scale:l,bearing:u,pitch:d}=e.view,{width:f,height:p}=e.camera,m=[s,c,l,u,d,f,p,a>0,e.mix.hex<.5,e.mix.fundamentals>.5,e.detail,this.version].join();m!==this.seen&&(this.seen=m,a>0&&this.stand(e),this.look(e));let h=o;a>0&&n.update(e,a)&&(h=!0),this.tethers.update(e,a),this.glow.update(e,a);let g=this.context.engine.get(`tiles`);return r.update(e,i-a,g&&((e,t,n)=>g.heightAt(e,t,n)))&&(h=!0),h}stand({scale:e,bounds:[t,n,r,i]}){let{stands:a,things:o,fleet:s,grounds:c}=this.town,l=ao(e)/2,u=C9(Math.log10(e/.8)),d=C9(Math.log2(1.6/e)/2),f=2.9-.3*u+d;this.tethers.start(),this.glow.start();for(let p=0;p<o.length;p++){let m=a.at(p,e),{x:h,y:g,dx:_,dy:v,size:y,grown:b}=m,x=y*l*1.5;if(!y||h<t-x||h>r+x||g<n-x||g>i+x){s.place(p,0,0,S9,0,e);continue}s.place(p,h,g,m,y,e);let S=y*l,C=1+.15*u+d*(.1+.3*o[p].full*b);this.glow.add(h,g,m,S*f,this.lamps[p]*(1-this.lost[p])*(1-this.still[p])*C*(.6+.4*Math.min(1,S*e/20)),S*.9,S*w9);let w=Math.hypot(_,v),T=C9((w/S-1)/.25)*Math.max(0,b*2-1);T>.01&&p<a.plants&&this.tethers.add(h,g,m,o[p].x,o[p].y,c[p],T,.74*S/w)}this.glow.finish(2.6-1.2*d)}look(e){let{scale:t}=e.view,{camera:n}=e,r=e.mix.hex<.5,{width:i,height:a}=n,{stands:o,things:s,marks:c,fleet:l}=this.town,u=[],d=e.mix.fundamentals>.5;this.inView=[];for(let f=0;f<s.length;f++){let p=s[f],m=this.lit.has(f),h=f<o.plants,g=p.x,_=p.y,v=0,y=o.at(f,t);if(r){if((h?p.from?_a(t,p.from):1:1-_a(t,K.largeRefineries*1.12))<.5&&!m)continue}else{if(y.grown<(h?.5:.86))continue;g=y.x,_=y.y,v=y.size*ao(t)}let b=n.screenOf(g,_,n.groundZ);if(b.depth<=0||b.x<-40||b.x>i+40||b.y<-40||b.y>a+60||(this.inView.push(f),d&&!m&&!this.lost[f])||!m&&(b.x<0||b.x>i||b.y<0||b.y>a))continue;let x=r?c.radiusOf(f,e):0,S=this.nameOf(f,g,_,r?2*x:v*n.scaleAt(b.depth),t,r);S&&u.push({...S,covers:r?[x+1,x+1,x+1]:l.coverOf(f,y,e)})}!r&&t>K.unitNames*.8&&u.push(...this.unitNames(e)),this.names=u}nameOf(e,t,n,r,i,a){let o=this.town.things[e],s=this.lost[e],c=this.context.inputs.get(`scenario`)?.outages,l=this.lit.has(e),u=o.members.length>1?void 0:this.reports.get(o.id),d=s>0?((e,t)=>`Scenario: ${o5(e5(e,t),`b/d`)} offline`)(o,c):u&&(u.isClosed?l5(u):u.state===`normal`?null:`${c5[u.state]}${u.published?`, ${p(u.published)}`:``}`),f=a?7:(25-10*C9(Math.log2(i/.4)/1.6))*(o.capacity>0?1:2.4);return!l&&!s&&r<f?null:{id:o.id,kind:`asset`,text:d?`${d}
${o.name}`:o.name,detail:function(e,t){let{capacity:n,refineries:r}=r5(e,t);return e.members.length>1?r?`${s5(n)}, ${(e=>`${e} ${e===1?`refinery`:`refineries`}`)(r)}`:`closed`:e.capacity>0?s5(e.capacity):`no crude unit`}(o,this.reports),x:t,y:n,strong:l,...o.members.length>1&&{short:s5(r5(o,this.reports).capacity)},...d&&{mark:s>0||!u?`#e5484d`:b7[u.state].fill},priority:l?W.selected:s>0?W.value:W.asset+Math.min(98,Math.sqrt(o.capacity/1e3)*1.9)}}unitNames(e){let{stands:t,things:n,fleet:r}=this.town,{scale:i,view:a}=e,o=this.inView.filter(e=>e<t.plants),s=e=>{let n=t.at(e,i);return Math.hypot(n.x-a.x,n.y-a.y)},c=o.includes(this.selected)?this.selected:o.reduce((e,t)=>e<0||s(t)<s(e)?t:e,-1);if(c<0)return[];let{z0:l,z1:u}=t.at(c,i);return function(e,t,n,r,i,a){let{camera:o,detail:s}=e,c=U.uRelief.value,l=(i.z0+(i.z1-i.z0)*s)*c,u=t.members[0],d=u5.flatMap(e=>{let t=f5(u,e.id),n=t===null?null:r(e.id);if(!n||t===null)return[];let i=l+n.z,a=o.screenOf(n.x,n.y,i),s=p5(u,e);return[{id:e.id,name:e.name,value:s,capacity:t,x:n.x,y:n.y,z:i,sx:a.x,sy:a.y,wide:Math.max(e.name.length*v5,s.length*y5),side:1,row:0}]});if(!d.length)return[];let f=d.map(e=>e.sx),p=(Math.min(...f)+Math.max(...f))/2;for(let e of d)e.side=e.sx<p?-1:1;let m=d;for(;b5(m)>_5&&!n;){let e=m.reduce((e,t)=>t.capacity<e.capacity?t:e);m=m.filter(t=>t!==e)}let h=Math.min(...m.map(e=>e.sy))-16;return m.map(e=>({id:`unit ${e.id}`,kind:`part`,text:e.name,detail:e.value,x:e.x,y:e.y,z:(e.z-a(e.x,e.y))/Math.max(c,.001),align:e.side>0?`left`:`right`,lift:Math.round(e.sy-h+e.row*g5+h5/2),priority:n?W.selected-1:W.value+90,from:K.unitNames}))}(e,n[c],c===this.selected,e=>r.topOf(c,e,i),{z0:l,z1:u},(t,n)=>this.context.engine.get(`tiles`)?.heightAt(t,n,e)??0)}labels(){return this.town?this.names:[]}get signs(){let e=this.inView.map(e=>this.town.things[e]).filter(({members:e})=>e.length===1).map(({id:e})=>this.reports.get(e)?.state);return{isShut:e.includes(`shutdown`),isPartlyShut:e.includes(`partial`),isDark:this.inView.some(e=>this.still[e]>=1)}}hit(e,t,n){let{stands:r,things:i}=this.town,{id:a,x:o,y:s}=i[e],c=t.mix.hex<.5?null:r.at(e,t.scale);return{kind:`refinery`,layer:this.id,id:a,x:c?c.x:o,y:c?c.y:s,real:[o,s],distance:n}}pick(e,t,n){if(!this.town)return null;let{fleet:r,marks:i}=this.town,a=n.mix.hex<.5?i.pick(e,t,n):r.pick(e,t,n);return a&&this.hit(`thing`in a?a.thing:a.plant,n,a.distance)}card({id:e}){let t=this.town?.byId.get(e);if(t===void 0)return null;let{things:n,stands:r,names:i,total:a,source:o}=this.town,s=n[t],{inputs:c}=this.context,{reports:l}=this;return function(e){let{thing:t,total:n,source:r,runs:i,reports:a,scenario:o}=e,{members:s,capacity:c,idle:l}=t,u=s[0],d=[],f=s.length>1?void 0:a.get(u.id),m=r5(t,a),g=e=>`${h(e/n*100,`%`)}% of U.S. crude capacity`;if(s.length>1){let t=s.filter(e=>yx(e)&&!m.closed.includes(e)),n=s.filter(e=>!yx(e)),r=t.length>6?t.slice(0,5):t,i=t.slice(r.length);d.push({name:`Crude capacity`,value:s5(m.capacity),detail:g(m.capacity)});for(let t of r)d.push({name:e.names.get(t.id),value:o5(t.capacity_bcd,`b/d`)});i.length&&d.push({name:`${i.length} more`,value:o5(i.reduce((e,t)=>e+t.capacity_bcd,0),`b/d`),detail:i.map(t=>e.names.get(t.id)).join(`, `)}),m.closed.length&&d.push({name:`Closed`,value:o5(c-m.capacity,`b/d`),detail:`${m.closed.map(t=>`${e.names.get(t.id)}: ${b(l5(a.get(t.id)))}`).join(`; `)}. Not counted above`}),n.length&&d.push({name:`Also here`,value:`${n.length} without a crude unit`,detail:n.map(t=>e.names.get(t.id)).join(`, `)})}else{d.push(c>0?{name:`Crude capacity`,value:o5(c,`b/d`),detail:f?.isClosed?`Before it closed`:g(c)}:{name:`Crude capacity`,value:`none`,detail:`The report lists other units only`});for(let e of u5)d5.includes(e.id)&&f5(u,e.id)&&d.push({name:e.name,value:p5(u,e)});f?d.push(function(e){let{isClosed:t,state:n,text:r,publisher:i,published:a}=e,o=[i&&w(i),a&&p(a)].filter(Boolean).join(`, `),s=t?`The plant stands dark, and no total counts it.`:r??``;return{name:`Status`,value:t?l5(e):c5[n],detail:`${s}${o&&` Source: ${o}`}`.trim()}}(f)):u.eia_class===`idle`&&!l&&d.push({name:`In EIA's list`,value:`idle`})}l>0&&d.push({name:`Idle`,value:l>=c?`all of it`:o5(l,`b/d`),detail:l>=c?`The plant stands dark on the map`:void 0}),d.push(m5(t.region,i,i5(t,a)<1)),o&&e5(t,o.outages)>0&&d.push({name:`Scenario`,value:`${o5(e5(t,o.outages),`b/d`)} offline`,detail:`${o.name}. An assumption, not an observation`});let _=nm(t.region)?`${Ep(t.region)} ${Tp[t.region].name}`:t.region,v=s.length>1?`One miniature for the units of all plants together. The arrangement, tanks and flares are illustrative.`:`The units are as reported. Their arrangement, the tanks and the flare are illustrative.`;return{title:s.length>1?t.name:u.name,subtitle:s.length>1?`Refining centre, ${_}`:`${u.operator}, ${u.site}, ${u.state}`,evidence:`observed`,note:e.note?`${e.note} ${v}`:v,rows:d,period:`Capacity on ${p(u.capacity_date)}`,source:`${r}, released ${p(u.released)}`,action:s.length>1?`Zoom to its refineries`:`Open refinery`,...f?.url&&{link:{name:f.publisher?w(f.publisher):`Source of the status`,url:f.url}}}}({thing:s,names:i,total:a-n.reduce((e,{id:t,capacity:n},i)=>e+(i<r.plants&&l.get(t)?.isClosed?n:0),0),source:o,runs:Cx(s.region,c.get(`runs`),c.get(`playback`)),reports:l,scenario:c.get(`scenario`),note:c.get(`refineries`)?.note})}list(e){return this.inView.map(t=>{let n=this.town.things[t],{capacity:r}=r5(n,this.reports);return{hit:this.hit(t,e,0),name:n.name,size:r>0?s5(r):n.capacity>0?`closed`:`no crude unit`,weight:r}})}dispose(){this.stops.forEach(e=>e()),this.clear(),this.tethers.dispose(),this.glow.dispose()}};function*v9(e){let t=[];for(let{members:n}of e.things)t.push(n7(n)),yield;e.trains.full=g9(t),yield*e.fleet.complete(t)}var y9=600,b9=6,x9=24,S9={z0:0,z1:0},C9=e=>Math.min(1,Math.max(0,e)),w9=.085,T9=1.25,E9=e=>[new _9(e)];function eS(e,t,n){let r=!1;for(let i of e)for(let e=0,a=i.length-1;e<i.length;a=e++){let o=i[e],s=i[a];o[1]>n!=s[1]>n&&t<(s[0]-o[0])*(n-o[1])/(s[1]-o[1])+o[0]&&(r=!r)}return r}var tS=4,nS=1.2,rS=45,iS=4096,aS=8,oS=(e,t)=>(e+iS/2)*iS+t+iS/2,sS=e=>[Math.floor(e/iS)-iS/2,e%iS-iS/2];function cS(e){let t=new Map;for(let n of e)for(let e=1;e<n.length;e++){let[r,i]=n[e-1],a=n[e][0]-r,o=n[e][1]-i,s=Math.max(a*a+o*o,1e-12),c=Math.ceil(Math.sqrt(s)/aS);for(let e=0;e<c;e++){let[n,l,u,d]=[r+a*e/c,i+o*e/c,r+a*(e+1)/c,i+o*(e+1)/c];for(let e=Math.ceil((Math.min(n,u)-aS)/tS);e*tS<=Math.max(n,u)+aS;e++)for(let n=Math.ceil((Math.min(l,d)-aS)/tS);n*tS<=Math.max(l,d)+aS;n++){let c=e*tS-r,l=n*tS-i,u=Math.min(1,Math.max(0,(c*a+l*o)/s)),d=Math.hypot(c-a*u,l-o*u),f=oS(e,n);d<(t.get(f)??aS)&&t.set(f,d)}}}return t}var lS=([e])=>{let t=e.map(e=>e[0]),n=e.map(e=>e[1]);return[Math.min(...t),Math.min(...n),Math.max(...t),Math.max(...n)]},uS=e=>e.reduce((t,[n,r],i)=>{let[a,o]=e[(i||e.length)-1];return t+a*r-n*o},0),dS=([e])=>Math.abs(uS(e))/2,fS=26,pS=4e3,mS=`One pumpjack stands for 100,000 b/d. Positions are illustrative.`,hS=[-148.62,70.26],gS=[-90,27.75],_S={PERMIAN:[-103.4,30.95],EAGLE_FORD:[-99.35,28.45]},vS={OTHER_LOWER_48:`Other fields, lower 48 states`,GULF:`Federal waters of the Gulf`,ALASKA:`Alaska`};function yS(e){let t=Math.min(1,Math.max(0,Math.log2(e/.9)/1.6));return .4+.4*t*t*(3-2*t)}var bS=[.42,.6],xS=1.5,SS=(e,t,n,r=0)=>({model:`pumpjack`,x:e,y:t,z:pn,size:n,turn:r}),CS=[[.26,.5,.74],[.36,.64],[.12,.36,.6],[.55]].map(e=>[be(-.88,-.5,.88,.47,`yard`),SS(-.05,.14,.86),...e.map((t,n)=>((e,t,n,r)=>({model:r%3==1?`tank`:`coneTank`,x:e,y:t,z:pn,size:n,fill:.3,between:[84,1e9]}))(t,-.33,e.length>1?.165:.22,n))]),wS=[be(-.9,-.5,.9,.56,`yard`),SS(-.02,-.16,.88),SS(-.46,.36,.46,.12),SS(.47,.36,.46,-.1)],TS=.4,ES={well:.42,group:.8},eC=({x:e,y:t,ground:n,size:r,turn:i,from:a,to:o,parts:s})=>Cn(s,{x:e,y:t,ground:n,size:r,turn:i,from:a,to:o}),tC={fill:.13,line:.6},nC={fill:.07,line:.35},rC=.4,iC=[10,6,6],aC=`#c2a377`,oC=`
uniform vec3 uSand;
void main() {
  gl_FragColor = vec4(uSand, uShown);
  #include <colorspace_fragment>
}`,sC=[52,15],cC=2,lC=class{context;floors;lights;id=`basins`;object=new ga;moves=0;asked=!1;fields=null;outlines=new Map;batches=new Map;wells=[];owners=[];names=[];written={far:[],near:[],flat:[]};isFlat=!1;edges=new Map;flat=null;scale=1;lit=``;hovered=``;edge=null;stops;constructor(e,t,n){this.context=e,this.floors=t,this.lights=n;let{engine:r,inputs:i}=e,a=()=>this.build(),o=()=>this.mark();this.stops=[i.on(`basins`,a),i.on(`refineries`,a),i.on(`pointed`,o),i.on(`selected`,o),r.on(`hover`,e=>{this.hovered=e?.layer===this.id?e.id:``,o()})]}get all(){return this.context.inputs.get(`basins`)?.basins??[]}build(){let{fields:e,all:t,batches:n,context:{world:r,inputs:i,engine:a}}=this,o=this.wells=[];for(let e of n.values())e.dispose();if(n.clear(),this.dropFlat(),this.object.clear(),this.owners=[],this.names=[],this.moves++,this.lights?.put(this.id,[]),!e||!t.length)return;let s=(i.get(`refineries`)?.refineries??[]).map(e=>{let[t,n]=q(e.lon,e.lat);return{x:t,y:n,km:fo(e.capacity_bcd/1e3)*aa(K.pumpjacks)/2}});t.forEach(({id:t,output:n},i)=>{if(n===null)return;let a=function(e,t){let n=t.filter(({properties:t})=>t.kind===`play`&&t.output_area===e&&t.id!==`mon004`),r=n.filter(({properties:e})=>e.oil_series||e.id.startsWith(`mon`));return(r.length?r:n).flatMap(e=>rs(e).map(e=>e.map(e=>e.map(e=>q(e[0],e[1])))))}(t,e),c=z(t),l=()=>-.42+.84*c(),u=(e,[t,n],a,s,c)=>o.push({basin:i,x:t,y:n,ground:r.ground(t,n),size:a,turn:s,parts:e,...c,slots:[]});this.outlines.set(t,a);let d=a.length?function(e,t,n,r){let i=z(n),a=[],o=e.map(dS),s=o.reduce((e,t)=>e+t,0),c=e.map(lS),l=t=>{for(let n=0;n<pS/fS;n++){let n=i()*s,a=Math.max(0,o.findIndex(e=>(n-=e)<0)),[l,u,d,f]=c[a],p=l+(d-l)*i(),m=u+(f-u)*i();if(eS(e[a],p,m)&&r(p,m,t))return[p,m]}return null};for(;a.length<t;){let e=null,t=-1;for(let n=0;n<=2&&!e;n++)for(let r=0;r<fS;r++){let r=l(n);if(!r)break;let i=a.reduce((e,t)=>Math.min(e,Math.hypot(t[0]-r[0],t[1]-r[1])),1/0);i>t&&(t=i,e=r)}if(!e)break;a.push(e)}return a}(a,n===null?0:Math.floor(n/100),t,(e,t,n)=>function(e,t,n,r,i){let{coarse:a,fine:o}=e,s=a.at(n,r),c=o.at(n,r);return s<0||a.isWater(s)||c>=0&&o.isWater(c)||i<2&&(a.cover[s]===r_.foreign||c>=0&&o.cover[c]===r_.foreign)||i<2&&(a.relief[s]>=i_.mountains||c>=0&&o.relief[c]>=i_.mountains)?!1:i>0||!t.some(e=>Math.hypot(e.x-n,e.y-r)<e.km+11)}(r,s,e,t,n)):[];for(let e of d)u(CS[Math.floor(c()*CS.length)],e,yS(this.scale),l(),{from:K.pumpjacks});if(t===`OTHER_LOWER_48`)return;let f=n>=300,p=(e=>Math.min(1.4,Math.max(.85,.6*Math.sqrt(e/1e3))))(n),m={text:vS[t]??this.all[i].name,detail:`${V(n)} kb/d crude`,priority:W.asset+20+Math.min(70,n/100)};if(t===`ALASKA`){let[e,n]=q(...hS);u(wS,[e,n],p,l()*.6,{}),this.names.push({basin:t,on:[`far`,`near`,`flat`],label:{...m,id:t,kind:`asset`,x:e,y:n,lift:26,to:5}});return}let h=t===`GULF`?q(...gS):function(e){if(!e.length)return null;let t=e.reduce((e,t)=>e+t[0],0)/e.length,n=e.reduce((e,t)=>e+t[1],0)/e.length;return e.reduce((e,r)=>Math.hypot(r[0]-t,r[1]-n)<Math.hypot(e[0]-t,e[1]-n)?r:e)}(d),g=([e,n],r)=>({...m,id:t,kind:`region`,x:e,y:n,from:r,to:5});if(h){let e=_S[t]?q(..._S[t]):h;f&&t!==`GULF`&&u(wS,e,p,l()*.6,d.length?{to:K.pumpjacks}:{}),f&&this.names.push({basin:t,on:[`far`],label:{...m,id:`${t} group`,kind:`asset`,x:e[0],y:e[1],...t===`GULF`?{lift:0}:{covers:[17*p,14*p,8.5*p]}}}),this.names.push({basin:t,on:[`near`],label:g(d.length?uC(d,h):h,f?0:K.pumpjacks*1.3)})}let _=h??(a.length?function(e){let t=0,n=0,r=0;for(let i=1;i<e.length;i++){let[a,o]=e[i-1],[s,c]=e[i],l=a*c-s*o;r+=l,t+=(a+s)*l,n+=(o+c)*l}return[t/(3*r),n/(3*r)]}(a[0][0]):null);_&&(this.names.push({basin:t,on:[`flat`],label:{...m,id:`${t} group`,kind:`asset`,x:_[0],y:_[1],covers:iC,to:K.pumpjacks,...!f&&{priority:W.water}}}),this.names.push({basin:t,on:[`flat`],label:g(_,K.pumpjacks)}))});let c=new Map;for(let{parts:e}of o)for(let{model:t}of e)c.set(t,(c.get(t)??0)+1);for(let[e,t]of c){let r=new Co(e,t);n.set(e,r),this.object.add(r.object)}for(let e of o)e.slots=eC(e).map(({model:t,copy:r})=>{let i=n.get(t),a=i.count;return i.set(a,r),t===`pumpjack`&&this.owners.push(e),{batch:i,index:a}});this.floors.solid.put(this.id,o.flatMap(({x:e,y:t,size:n,parts:r,from:i=.1,to:a})=>{let o={x:e,y:t,rank:2e3,fixed:!0};return r===wS?[{...o,reach:n*.95,from:i,to:a}]:[{...o,reach:bS[0],from:i,to:xS},{...o,reach:bS[1],from:xS}]})),this.lights?.put(this.id,o.map(e=>({thing:e,from:e.from??0,to:e.to??1/0,strength:e.parts===wS?ES.group:ES.well}))),this.lit=``,this.mark(),a.invalidate()}mark(){let{inputs:e,engine:t,world:n}=this.context,r=t=>{let n=e.get(t);return n?.kind===`basin`?n.id:``},i=this.hovered||r(`pointed`)||r(`selected`),a=e=>this.names.filter(t=>t.on.includes(e)).map(({basin:e,label:t})=>e===i?{...t,strong:!0,priority:W.selected}:t);if(this.written={far:a(`far`),near:a(`near`),flat:a(`flat`)},i===this.lit||!this.wells.length)return;this.lit=i,this.owners.forEach(({basin:e},t)=>this.batches.get(`pumpjack`).set(t,{highlight:this.all[e].id===i?TS:0})),this.edge&&this.object.remove(this.edge.object),this.edge?.dispose();let o=this.edgeFor(i);this.edge=o.length?new mr(o.map((e,t)=>({id:String(t),points:e,color:`#d8b98a`,width:1.3,opacity:.8,casing:1.4})),{world:n,order:2}):null,this.edge&&this.object.add(this.edge.object),t.invalidate()}edgeFor(e){let t=this.edges.get(e);return t||this.edges.set(e,t=function(e){let t=new Map,n=(e,n)=>t.get(oS(e,n)),r=e.map(lS),i=e.map(cS);for(let n of i)for(let a of n.keys())if(!t.has(a)){let[n,o]=sS(a),s=n*tS,c=o*tS,l=-8;for(let t=0;t<e.length&&l<aS;t++){let[n,o,u,d]=r[t],f=i[t].get(a)??aS,p=s>=n&&s<=u&&c>=o&&c<=d&&eS(e[t],s,c);l=Math.max(l,p?f:-f)}t.set(a,l+nS)}let a=new Map,o=new Map,s=(e,t,r)=>{let i=oS(e,t)*2+r,o=n(e,t),s=o/(o-n(e+1-r,t+r));return a.set(i,[(e+s*(1-r))*tS,(t+s*r)*tS]),i};for(let e of t.keys()){let[t,r]=sS(e),i=[n(t,r),n(t+1,r),n(t+1,r+1),n(t,r+1)];if(i.includes(void 0))continue;let a=[[t,r,0],[t+1,r,1],[t,r+1,0],[t,r,1]],c=e=>[0,1,2,3].filter(t=>i[t]>0===e&&i[(t+1)%4]>0!==e),l=c(!0),u=c(!1);for(let e of l){let t=u.length<2?u[0]:(e+(i.reduce((e,t)=>e+t,0)>0?1:3))%4;o.set(s(...a[e]),s(...a[t]))}}let c=[];for(;o.size;){let e=[];for(let t=o.keys().next().value;t!==void 0;){e.push(a.get(t));let n=o.get(t);o.delete(t),t=n}e.reduce((t,n,r)=>r?t+Math.hypot(n[0]-e[r-1][0],n[1]-e[r-1][1]):0,0)>=rS&&c.push(e)}return c}(this.outlines.get(e)??[])),t}drawFlat(){let{context:{world:e},all:t}=this,n=t.filter(({id:e})=>this.outlines.get(e)?.length).map(({id:e})=>e),r=n.find(e=>!this.edges.has(e));if(r)return this.edgeFor(r),!0;let i=(t,n)=>{let r=new mr(t.flatMap(e=>this.edgeFor(e).map((t,r)=>({id:`${e}#${r}`,points:t,color:aC,width:1,opacity:n.line}))),{world:e,order:1}),i=f_(r0(t.map(e=>({polygons:function(e){let t=e.filter(e=>uS(e)>0).map(e=>[e]);for(let n of e)uS(n)<0&&t.find(([e])=>eS([e],...n[0]))?.push(n);return t}(this.edgeFor(e)),tag:0}))),oC,{uSand:{value:new R(aC)}});return this.object.add(i,r.object),{look:n,line:r,area:i}};return this.flat={named:i(n.filter(e=>e!==`OTHER_LOWER_48`),tC),shared:i(n.filter(e=>e===`OTHER_LOWER_48`),nC)},!1}showFlat({look:e,line:t,area:n},r,i){let a=this.context.inputs.get(`measure`)!==null&&r.shown(`measure`)>0;t.update(r,i),n.visible=i>0,n.material.uniforms.uShown.value=i*e.fill*(a?rC:1)}dropFlat(){for(let{line:e,area:t}of Object.values(this.flat??{}))this.object.remove(e.object,t),e.dispose(),t.geometry.dispose(),t.material.dispose();this.flat=null}update(e){this.asked||(this.asked=!0,vt(`fields`).then(e=>{this.fields=e,this.build()}).catch(e=>{console.error(e),this.asked=!1}));let t=e.shown(this.id),n=t*e.mix.hex,r=t*(e.mix.terminal+e.mix.flows),i=yS(e.scale);if(this.isFlat=e.mix.hex<.5,Math.abs(i-yS(this.scale))>.004){this.scale=e.scale;for(let e of this.wells)e.parts!==wS&&(e.size=i,eC(e).forEach(({copy:t},n)=>{let{batch:r,index:i}=e.slots[n];r.set(i,t)}))}let a=!1;for(let t of this.batches.values())t.update(e,n)&&(a=!0);let o=r>0&&!this.flat&&this.wells.length>0&&this.drawFlat();return this.flat&&(this.showFlat(this.flat.named,e,r),this.showFlat(this.flat.shared,e,r*_a(e.scale,K.pumpjacks))),this.edge?.update(e,t)||a||o}labels({scale:e}){return this.isFlat?this.written.flat:e<K.pumpjacks?this.written.far:this.written.near}clears(e){return this.wells.flatMap(({x:t,y:n,parts:r,size:i,from:a=0,to:o=1/0})=>e>=a&&e<o?[{at:[t,n],size:r===wS?i:yS(e)}]:[])}pick(e,t,n){if(this.isFlat)return this.pickFlat(e,t,n);let r=this.owners[this.batches.get(`pumpjack`)?.pick(e,t,n)??-1];return r?{kind:`basin`,layer:this.id,id:this.all[r.basin].id,x:r.x,y:r.y,distance:0}:null}pickFlat(e,t,n){let{flat:r}=this,{camera:i,scale:a}=n,o=this.names.find(({on:n,label:{x:r,y:o,from:s=0,to:c=1/0}})=>{if(!n.includes(`flat`)||a<s||a>c)return!1;let l=i.screenOf(r,o,0);return Math.abs(l.x-e)<sC[0]&&Math.abs(l.y-t)<sC[1]});if(o)return{kind:`basin`,layer:this.id,id:o.basin,x:o.label.x,y:o.label.y,distance:cC};let s=r?.named.line.pick(e,t,n,5)??r?.shared.line.pick(e,t,n,5);return s?{kind:`basin`,layer:this.id,id:s.id.split(`#`)[0],x:s.x,y:s.y,distance:s.distance+4}:null}card({id:e}){let t=this.context.inputs.get(`basins`),n=t?.basins.find(t=>t.id===e);if(!t||!n)return null;let{output:r}=n,i=this.isFlat?0:this.wells.filter(e=>this.all[e.basin]===n&&e.parts!==wS).length,a=e===`OTHER_LOWER_48`?`EIA reports one figure for all these fields together`:e===`ALASKA`?`EIA publishes no outline of these fields. The ${this.isFlat?`name`:`group`} stands where the Trans-Alaska Pipeline begins`:e===`GULF`?`Platforms stand at their real positions`:`Outlines: EIA, tight oil and shale gas plays, December 2021`;return{title:vS[e]??n.name,subtitle:`Crude oil output`,evidence:am(t.data_class),rows:[{name:`Output`,value:r===null?`no data`:`${V(r)} kb/d`},...i?[{name:`Pumpjacks`,value:String(i),detail:`From one step closer`}]:[],{name:`Area`,value:e===`GULF`?`Offshore`:`Onshore`,detail:a}],period:`In ${Si(t.month)}`,source:`${t.source}, released ${new Date(t.released).toLocaleDateString(`en-US`,{day:`numeric`,month:`long`,year:`numeric`,timeZone:`UTC`})}`,ref:n.series,note:[t.note,e!==`GULF`&&!this.isFlat&&mS].filter(Boolean).join(` `)||void 0}}list(e){let[t,n,r,i]=e.bounds,a=(e,a)=>e>t&&e<r&&a>n&&a<i;return this.all.flatMap((e,t)=>{let n=this.names.find(t=>t.basin===e.id&&t.on.some(e=>e===`flat`===this.isFlat))?.label,r=this.wells.find(e=>e.basin===t&&a(e.x,e.y))??(n&&a(n.x,n.y)?n:null);return r?[{hit:{kind:`basin`,layer:this.id,id:e.id,x:r.x,y:r.y,distance:0},name:vS[e.id]??e.name,size:e.output===null?`no data`:`${V(e.output)} kb/d`,weight:(e.output??0)*100}]:[]})}dispose(){this.stops.forEach(e=>e());for(let e of this.batches.values())e.dispose();this.edge?.dispose(),this.dropFlat(),this.object.clear()}};function uC(e,[t,n]){let r=[t,n],i=-1/0;for(let a=-8;a<=8;a++)for(let o=-8;o<=8;o++){let s=[t+a*9,n+o*7],c=Math.min(...e.map(e=>Math.max(Math.abs(e[0]-s[0])/2.5,Math.abs(e[1]-s[1])))),l=Math.min(c,32)-.12*Math.hypot(a*9,o*7);l>i&&(i=l,r=s)}return r}var dC=420,fC=2.7,pC=2.8,mC=30,hC=7,gC=new Float64Array(7),_C={z0:0,z1:0},vC=Object.keys(wo).indexOf(`pipelines`)+.5,yC=e=>e>=1?0:(.62*Math.exp(-e*9)+.38*Math.exp(-e*2.6))*(1-e)**2,bC=class{context;id=`site lights`;object=new ga;glow=new m7(dC);lamps=new Map;found=new Float64Array(dC*hC);seen=new Float64Array(gC.length).fill(NaN);version=0;constructor(e){this.context=e,this.object.add(this.glow.object)}put(e,t){this.lamps.set(e,t),this.version++}update(e){return this.object.renderOrder=vC,e.mix.hex>0&&this.isNew(e)&&this.gather(e),this.glow.update(e,e.mix.hex),!1}isNew(e){let{seen:t}=this,{view:n,bounds:r}=e,i=0,a=1,o=!1;for(let t of this.lamps.keys())e.shown(t)>0&&(i+=a),a*=2;gC[0]=n.x,gC[1]=n.y,gC[2]=n.scale,gC[3]=r[2]-r[0],gC[4]=i,gC[5]=this.stands(e)?.things.length??0,gC[6]=this.version;for(let e=0;e<gC.length;e++)t[e]!==gC[e]&&(t[e]=gC[e],o=!0);return o}stands(e){return e.shown(`refineries`)>0?this.context.engine.get(`refineries`)?.stands:null}gather(e){let{found:t,glow:n,lamps:r}=this,{scale:i,bounds:[a,o,s,c]}=e,l=ao(i)/2,u=0;for(let[n,d]of r)if(!(e.shown(n)<=0))for(let{thing:e,from:n,to:r,strength:f}of d){if(u===dC)break;if(i<n*.88||i>r*1.14)continue;let{shift:d}=e,p=e.size*l,m=p*fC,h=e.x+(d?.[0]??0)*l,g=e.y+(d?.[1]??0)*l;if(h<a-m||h>s+m||g<o-m||g>c+m)continue;let _=u++*hC;t[_]=h,t[_+1]=g,t[_+2]=e.ground.z0,t[_+3]=e.ground.z1,t[_+4]=m,t[_+6]=p,t[_+5]=f*_a(i,n)*(1-_a(i,r))*(.6+.4*Math.min(1,2*p*i/mC))}let d=this.plants(e);n.start();for(let e=0;e<u;e++){let r=e*hC,i=t[r],a=t[r+1],o=0;for(let e=0;e<d.length;e+=3){let t=d[e]-i,n=d[e+1]-a,r=d[e+2],s=t*t+n*n;s<r*r&&(o+=yC(s/(r*r)))}for(let n=0;n<u;n++){let r=n*hC,s=t[r]-i,c=t[r+1]-a,l=t[r+4],u=s*s+c*c;n!==e&&u<l*l&&(o+=t[r+5]*yC(u/(l*l)))}_C.z0=t[r+2],_C.z1=t[r+3],n.add(i,a,_C,t[r+4],t[r+5]/(1+2.6*o),t[r+6]*.9)}}plants(e){let{scale:t}=e,n=ao(t)/2,r=this.placed,i=this.stands(e);if(r.length=0,i)for(let e=0;e<i.things.length;e++){let{x:a,y:o,size:s}=i.at(e,t);s>0&&r.push(a,o,s*n*pC)}return r}placed=[];dispose(){this.glow.dispose()}},xC=e=>{let[t,n]=dn(e);return q(t,n)},SC=(e,t,n)=>`${Ti(e)}-${Math.round(t*10)}-${Math.round(n*10)}`,CC=1,wC=3,TC=({coarse:e},t,n)=>[[0,0],[wC,0],[-3,0],[0,wC],[0,-3]].every(([r,i])=>xo(e,t+r,n+i)),EC={origin:`Oil leaves here`,destination:`Oil arrives here`,transload:`Oil changes between rail and another way of transport`},ew={ethanol:{title:`Fuel ethanol plant`,fill:`#93996a`,parts:[{model:`ethanol`,x:0,y:0,size:1,beacon:!0}]},biodiesel:{title:`Biodiesel plant`,fill:`#7f8f63`,parts:[be(-.72,-.5,.72,.5),{model:`isom`,x:.26,y:-.02,z:.014,size:.6,beacon:!0},{model:`coneTank`,x:-.46,y:.22,z:.014,size:.34},{model:`coneTank`,x:-.46,y:-.24,z:.014,size:.3}]},"renewable diesel":{title:`Renewable diesel plant`,fill:`#6f9a86`,parts:[be(-.8,-.56,.8,.56),{model:`hydro`,x:.22,y:.16,z:.014,size:.64,beacon:!0},{model:`coneTank`,x:-.56,y:.26,z:.014,size:.32},{model:`tank`,x:-.56,y:-.22,z:.014,size:.32},{model:`coneTank`,x:-.08,y:-.34,z:.014,size:.25}]}},tw=`U.S. Army Corps of Engineers`,nw=e=>`${e>=100?V(e):e.toFixed(1)} million short tons`,rw=e=>Math.min(e.total_mst,e.petroleum_channel_mst??0);function iw(e,{x:t,y:n,dx:r,dy:i},a){return{land:e.ground(t-r*a,n-i*a),sea:e.ground(t+r*a,n+i*a)}}var aw=.2;function ow(e,t,n){let r=z(e),i=t>.4?5:t>.3?4:3,a=1.24/i,o=()=>Math.floor(r()*4)*Math.PI/2,s=[{model:`quay`,x:0,y:.04,size:.63,beacon:!0}];for(let e=0;e<i;e++)s.push({model:r()<.6?`tank`:`coneTank`,x:-.62+a*(e+.5),y:.28+a*.98/2,size:a*(.42+.06*r())/.7,turn:o(),fill:.4+.5*r()});let c=t>.4?[-.46,.46]:[r()<.5?-.3:.3];for(let e of c)s.push({model:`jetty`,x:e,y:-.2-.27,size:.44,...n?{ground:n,between:[0,1e9]}:{between:[1e9,1e9]}});return s}var sw=[0,.6,1.2,K.closeUp],cw=[K.closeUp,6,14,1/0],lw={coastal:[55,20],internal:[26,9]},uw=4,dw={coastal:`Sea port`,internal:`River port`,"great lakes":`Great Lakes port`},fw=2,pw=1.05,mw=.6,hw=.34;function gw(e,t,{world:n,rivers:r,channels:i}){let{fine:a}=n,o=xo(a,...e),s=To(a,...e,o?30:9),c=o?null:r.bank(...e,uw),l=[{model:`jetty`,x:0,y:0,size:1,beacon:!0}];if(c&&(!s||c.km<s.km)&&!xo(a,c.x,c.y)){let{x:e,y:r,dx:i,dy:a}=c;return{x:e,y:r,ground:n.ground(e-i*2,r-a*2),turn:po(i,a),shift:[-i*hw*t,-a*hw*t],parts:l}}if(s)return{x:s.x,y:s.y,ground:{z0:gi,z1:iw(n,s,2.8).sea.z1},turn:po(s.dx,s.dy),shift:[s.dx*mw*t,s.dy*mw*t],parts:l};let u=i.towards(...e,8);return{x:e[0],y:e[1],ground:n.ground(...e),turn:u?po(u.dx,u.dy):0,parts:o?l:[{model:`quay`,x:0,y:0,size:1,beacon:!0}]}}function _w(e){let t=null,n=()=>t??=Promise.all([vt(`waterways`),ha(e)]).then(([t,n])=>({world:e,rivers:n,channels:new da(t.filter(e=>e.properties.kind!==`sea lane`).flatMap(e=>lt(e).map(e=>e.map(e=>q(e[0],e[1])))))}));return[{from:0,read:async()=>{let[e,t]=await Promise.all([vt(`ports`),n()]);return(await en(function(e){let t=e.map(({properties:e})=>Ti(wt(e.name).replace(/^Port of (the )?/,``)));return e.map((e,n)=>({f:e,id:t.indexOf(t[n])===t.lastIndexOf(t[n])?t[n]:`${t[n]}-${e.properties.state.toLowerCase()}`}))}(e),({f:e,id:n})=>function(e,t,n){let{world:r,rivers:i,channels:a}=n,[o,s]=dn(e),c=q(o,s),l=e.properties,u=wt(l.name),d=rw(l);if(!d||c[0]<G.x0||c[0]>G.x1||c[1]<G.y0||c[1]>G.y1)return[];let f=d>=10,p=Math.min(.62,.2+.42*Math.sqrt(d/200)),m=l.petroleum_docks??0,h=[{name:`All cargo`,value:nw(l.total_mst)},{name:`Petroleum on its busiest channel`,value:nw(l.petroleum_channel_mst),detail:`Includes cargo that only passes through`},{name:`Imports, all cargo`,value:l.imports_mst===void 0?`no data`:nw(l.imports_mst)},{name:`Exports, all cargo`,value:l.exports_mst===void 0?`no data`:nw(l.exports_mst)},{name:`Docks for petroleum`,value:String(m)}],g={id:t,kind:`port`,tall:.4,glow:.6,size:p,rank:f?700+d:280+d*10,real:c,name:u,amount:`${nw(d)} at most`,weight:d*1e3,label:f?{kind:`asset`,priority:W.city-40+Math.min(80,d/2.5),from:3.2}:{kind:`note`,priority:W.minor+40+d*4,from:4.5},card:e=>({title:u,subtitle:`${dw[l.type]}, ${l.state}`,evidence:`observed`,rows:[...h,...Ee(e)],period:`Calendar year 2023`,source:`${tw}, principal ports and tonnage by waterway link`,note:`This map simplifies coasts and rivers, so the drawing stands at the nearest water that it shows. Quay and tanks are illustrative.`})},_={shape:`dock`,size:9+12*p,fill:`#c3ced3`,width:f?1.7:1.3},v=f?K.largePorts:K.sites,y=[],b=(e,t,n,r)=>y.push({...g,...e,from:t,...Number.isFinite(n)&&{to:n},others:r,patience:pw,mark:y.length?null:_}),x=(e,n)=>{let{land:i,sea:a}=iw(r,n,e.grid.radius*.35);return{x:n.x,y:n.y,ground:i,parts:ow(t,p,a),turn:po(n.dx,n.dy),shift:[-n.dx*aw*p,-n.dy*aw*p]}},S=ow(t,p,null),C=a.towards(...c,12),w={x:c[0],y:c[1],ground:r.ground(...c),parts:S,turn:C?po(C.dx,C.dy):0},T=({x:e,y:t,dx:n,dy:r})=>({x:e,y:t,parts:S,turn:po(n,r),shift:[-n*aw*p,-r*aw*p]}),E=i.bank(...c,uw),[D,O]=lw[l.type===`coastal`?`coastal`:`internal`];for(let[e,a,o]of[[r.coarse,sw,D],[r.fine,cw,O]]){let s=Math.max(v,a[0]),l=f||e===r.fine,u=({x:t,y:n})=>!xo(e,t,n),d=E&&u(E)?E:null,m=go(e,...c,o+fw*ao(s)/2),h=m.length>0&&m[0].km<=o;if(!d&&!h)xo(e,...c)||b(w,s,a.at(-1),ra(n,...c,t,p,f?s:K.closeUp));else for(let t=1;t<a.length;t++){let n=Math.max(v,a[t-1]),o=a[t],s=fw*ao(n)/2;if(o<=v)continue;let f=null,g=()=>f??=[...d?i.along(...c,d.km+s,p*ao(n)/6).filter(u).map(T):[],...h?m.slice(+!d).filter(e=>e.km<m[0].km+s).map(t=>x(e,t)):[]];b(d?{...T(d),ground:r.ground(d.x,d.y),follows:!0}:x(e,m[0]),n,o,l?g:void 0)}}return y}(e,n,t))).flat()}},{from:K.docks*.8,read:async()=>{let[e,t]=await Promise.all([vt(`docks`),n()]),r=new Map;return await en(e,e=>{let n=function(e,t){let[n,r]=dn(e),i=q(n,r),a=e.properties,o=me(a.name);if(i[0]<G.x0||i[0]>G.x1||i[1]<G.y0||i[1]>G.y1)return null;let s=`${Ti(o)}-${Math.round(i[0]*10)}-${Math.round(i[1]*10)}`,c=a.berth_ft??0,l=Math.min(.26,Math.max(.16,.14+c/9e3)),u=gw(i,l,t),d=u.x!==i[0]||u.y!==i[1],f=e=>e?`${V(e)} feet`:`no data`;return{id:s,kind:`port`,...u,real:i,size:l,tall:.4,from:K.docks,rank:200+(a.crude?40:0)+Math.min(c/40,40),mark:{shape:`dock`,size:a.crude?9:8,fill:a.crude?`#c08e6c`:`#8fa0a8`,width:1.1},name:o,amount:a.trade,weight:1+c/100,label:{kind:`note`,priority:W.minor+(a.crude?30:10)+Math.min(c/100,20),from:a.crude?9:14},card:e=>({title:o,subtitle:[a.town,a.state].filter(Boolean).join(`, `),evidence:`observed`,rows:[{name:`Trade`,value:a.trade},{name:`Depth at the berth`,value:f(a.depth_ft)},{name:`Length of the berth`,value:f(a.berth_ft)},{name:`Port`,value:a.port?wt(a.port):`Outside port limits`},{name:`Throughput`,value:`no data`,detail:`Not published by dock`},...Ee(e)],period:`Edition of November 2026, records of mixed age`,source:`${tw}, navigation facilities`,note:`${d?`Drawn at the nearest water that this map shows. `:``}Some records still name a former owner.`})}}(e,t);n&&r.set(n,(e.properties.berth_ft??0)+(e.properties.depth_ft??0))}),function(e,t){let n=new Map;for(let r of e){let e=n.get(r.id);(!e||t.get(r)>t.get(e))&&n.set(r.id,r)}return[...n.values()]}([...r.keys()],r)}}]}var vw=e=>{let{world:t,engine:n}=e,r=new vo(n,di[1],eT(e)),i=new bC(e),a=(t,n)=>new ho(e,r,t,n,i);return[new co(e),new lC(e,r,i),a(`platforms`,(e=>[{from:K.deepPlatforms*.8,read:async()=>function(e){let t=[...e].sort((e,t)=>Number(t.floating??!1)-Number(e.floating??!1)||t.water_depth_ft-e.water_depth_ft||(e.id<t.id?-1:1)),n=[];for(let e of t){let t=n.find(([t])=>Math.abs(t.x-e.x)<CC&&Math.hypot(t.x-e.x,t.y-e.y)<CC);t?t.push(e):n.push([e])}return n}((await vt(`platforms`)).map(e=>{let[t,n]=xC(e);return{...e.properties,x:t,y:n}})).map(t=>function(e,t){let[n,...r]=e,{x:i,y:a,floating:o=!1,water_depth_ft:s}=n,c=z(n.id),l=o||s>=1e3,u=me(n.name),d=`${n.area_name??`Offshore`} ${n.block}`,f=l?K.deepPlatforms:K.platforms,p=[{name:`Kind`,value:n.type},{name:`Water depth`,value:`${V(s)} feet`},{name:`Installed`,value:String(n.installed)},{name:`Block`,value:d},{name:`Production`,value:`no data`,detail:`Not published by platform in this list`}];return r.length&&p.push({name:`Beside it`,value:`${r.length} more ${r.length>1?`structures`:`structure`}`,detail:r.slice(0,4).map(e=>me(e.name)).join(`, `)+(r.length>4?` and ${r.length-4} others`:``)}),{id:n.id,kind:`platform`,x:i,y:a,ground:{z0:gi,z1:gi},size:o?.33:l?.25:.18,tall:1.1,glow:o?.5:.35,turn:-.5+c(),parts:[{model:o?`floater`:`platform`,x:0,y:0,size:1,beacon:!0}],from:Math.max(f,TC(t,i,a)?0:K.docks),markFrom:f,rank:100+(o?500:0)+s/100,mark:{shape:`triangle`,size:o?9:6.5,fill:o?`#9fb6bf`:`#6f858f`,fillOpacity:.9,outline:o?`#d3dfe4`:null,width:1},name:u,amount:`${V(s)} ft of water`,weight:s,label:o?{kind:`note`,priority:W.minor+60+s/300,from:2}:{kind:`note`,priority:W.minor+Math.min(50,s/40),from:l?3.4:9},card:e=>({title:u,subtitle:n.operator?`Offshore platform, ${me(n.operator)}`:`Offshore platform`,evidence:`observed`,rows:[...p,...Ee(e)],period:`Structures standing on 29 December 2026`,source:`U.S. Bureau of Ocean Energy Management`,note:`The list does not say whether a platform produces today. Platforms in state waters are not in it.`})}}(t,e))}])(t)),a(`ports`,_w(t)),a(`terminals`,na(t)),a(`rail`,(e=>[{from:K.sites*.8,read:async()=>{let[t,n]=await Promise.all([vt(`rail`),ha(e)]);return en(t,t=>function(e,t){let[n,r]=xC(e),i=ur(t,n,r,.3,K.sites),{name:a,town:o,state:s,handling:c,station_type:l,facility:u}=e.properties,d=me(a),f=z(a+o),p=c.charAt(0).toUpperCase()+c.slice(1);return{id:SC(d,n,r),kind:`rail`,x:n,y:r,ground:t.world.ground(n,r),...i&&{shift:i,follows:!0},size:.3,tall:.35,glow:.45,turn:-.45+.9*f(),parts:[{model:`railRack`,x:0,y:0,size:1,beacon:!0}],from:K.sites,rank:280,others:ra(t,n,r,a,.3),mark:{shape:`bar`,size:3.6,stretch:3,fill:`#a89c88`,outline:null},name:d,detail:`Rail ${c.replace(`, `,` and `)}`,amount:p,weight:500,label:{kind:`note`,priority:W.minor+35,from:2.8},card:e=>({title:d,subtitle:`Rail terminal for crude oil, ${o}, ${s}`,evidence:`observed`,rows:[{name:`Handling`,value:p},{name:`Role`,value:EC[l]??l},{name:`Site`,value:u.charAt(0).toUpperCase()+u.slice(1)},{name:`Capacity`,value:`no data`,detail:`EIA publishes none`},...Ee(e)],period:`2017 to 2018`,source:`U.S. Energy Information Administration, crude oil rail terminals`,note:`EIA has published no newer list. Many of these sites may be idle today.${i?` ${sa}`:``}`})}}(t,{world:e,rivers:n}))}}])(t)),a(`biofuels`,(e=>[`ethanol`,`biodiesel`,`renewable diesel`].map(t=>({from:K.sites*.8,read:async()=>{let[n,r]=await Promise.all([vt(t===`renewable diesel`?`renewableDiesel`:t),ha(e)]);return en(n,n=>function(e,t,n){let[r,i]=xC(e),a=e.properties,{title:o,fill:s,parts:c}=ew[t],l=an(a.name,a.operator),u=a.capacity_mbd??0,d=Math.min(.5,Math.max(.22,.42*Math.sqrt(u/26))),f=ur(n,r,i,d,K.sites);return{id:SC(l,r,i),kind:`plant`,x:r,y:i,ground:n.world.ground(r,i),...f&&{shift:f,follows:!0},size:d,tall:.7,glow:.55,turn:-.25+.5*z(l+r)(),parts:c,from:K.sites,rank:150+u,others:ra(n,r,i,l,d),mark:{shape:`diamond`,size:5.5+9*d,fill:s,fillOpacity:.85,outline:`#c9cfb2`,width:1},name:l,detail:u?xt(u):void 0,amount:u?xt(u):`no capacity reported`,weight:u*100,label:{kind:`note`,priority:W.minor+20+Math.min(60,u),from:u>=15?2.2:4},card:e=>({title:l,subtitle:`${o}, ${me(a.town)}, ${a.state}`,evidence:`observed`,rows:[{name:`Capacity`,value:u?xt(u):a.capacity_mbd===0?`0 b/d, as published`:`no data`,detail:a.capacity_mmgal_y?`${V(a.capacity_mmgal_y)} million gallons a year`:void 0},...a.position===`town`?[{name:`Position`,value:`Approximate`,detail:`Only the town is known`}]:a.note?[{name:`Position`,value:`Checked`,detail:a.note}]:[],...Ee(e)],period:`1 January 2026`,source:`U.S. Energy Information Administration, U.S. biofuels operable production capacity`,...f&&{note:`This map simplifies coasts and rivers, so the site stands on the nearest dry ground.`}})}}(n,t,{world:e,rivers:r}))}})))(t)),i]},yw=e=>t=>{let n=e.things.map(({name:n},r)=>{let{x:i,y:a,size:o}=e.at(r,t);return{x:i,y:a,half:o*ao(t)/2,name:r<e.plants?n:``}}).filter(e=>e.half>0);return[...n,...n.flatMap(e=>Ew(e,n,t))]},bw=13,xw=5.7,Sw=62,Cw=5,ww=.77,Tw=3.2;function Ew({x:e,y:t,half:n,name:r},i,a){if(!r||a<Tw||n*a<11)return[];let o=Math.max(r.length*xw,Sw)/a,s=bw/ww/a,c=n*.8,l=Cw/a;for(let[n,r]of[[e,t-c-l-s],[e+c+l+o/2,t],[e-c-l-o/2,t]]){if(i.some(e=>Math.abs(e.x-n)<o/2+e.half*.7&&Math.abs(e.y-r)<s+e.half*.7))continue;let e=Math.max(2,Math.round(o/(2*s)));return Array.from({length:e},(t,i)=>({x:n+((i+.5)/e-.5)*o,y:r,half:s,soft:!0}))}return[]}function eT({engine:e,inputs:t}){let n,r,i=``,a=``,o=!0;return(s,c)=>{let l=e.get(`refineries`)?.stands,u=t.get(`refineries`)?.refineries,d=l??u,f=t.get(`playback`)?.data,p=t.get(`gauges`);r!==(f??p)&&(r=f??p,i=(f?.stocks??p?.gauges??[]).map(e=>e.id).join());let m=c.mix.hex<1?a:c.shown(`storage`)>0?i:``,h=c.shown(`refineries`)>0;if(d===n&&m===a&&h===o)return;n=d,a=m,o=h;let g=(h?u??[]:[]).map(({lon:e,lat:t,capacity_bcd:n})=>{let[r,i]=q(e,t);return{x:r,y:i,size:fo(n/1e3)}}),_=l&&h?yw(l):e=>g.map(({x:t,y:n,size:r})=>({x:t,y:n,half:r*aa(e)/2})),v=a.split(`,`).flatMap(e=>E0[e]??[]);s.solid.keep(e=>[..._(e),...v.filter(t=>!t.isRegion||e<2.4).map(({at:[t,n]})=>({x:t,y:n,half:Er(e)*.4}))]),s.flat.keep(e=>g.map(({x:t,y:n,size:r})=>({x:t,y:n,half:(4+4*r)/e})))}}var tT=`houston@-95.39,29.79 -94.65,29.25 gulf@-93.75,28.75 off_texas@-92.9,27.9 mid_gulf@-90.6,26.5 -87.6,25.2 -84.7,24.2 -82.5,23.95 -81.0,24.25 -79.85,24.85 florida@-79.4,26.15 bahamas@-79.3,27.4 -79.75,29.2 off_georgia@-79.9,30.4 -78.9,32.2 -77.2,33.5 -75.0,35.3 -74.65,37.0 delaware@-74.3,38.4 jersey@-73.75,39.3 ambrose@-73.75,40.3 new_york_harbor@-74.02,40.7(port_arthur@-93.89,29.9 -93.8,29.35 gulf(off_texas -88.5,27.6 -84.3,27.3 -82.9,27.5 tampa@-82.48,27.97(florida port_everglades@-80.15,26.14(off_georgia -81.2,30.4 jacksonville@-81.66,30.34(delaware -75.1,38.85 -75.55,39.45 philadelphia@-75.13,40.01(ambrose -73.0,40.2 -71.5,40.5 -69.6,40.6 cape_cod@-69.2,41.6 -69.9,42.2 boston@-71.05,42.37(cape_cod -67.6,43.2 -66.4,44.5 saint_john@-66.07,45.27(new_york_harbor -73.95,41.0 -73.95,41.9 albany@-73.8,42.67(tuxpan@-97.37,20.94 -96.6,21.4 -94.4,23.0 -90.5,24.6 -87.6,25.2(europe_north@-57.4,43.4 europe_bank@-63.4,41.8 -68.0,40.3 -70.5,39.9 -72.6,40.05 ambrose(europe_bank -67.0,41.9 -69.5,42.35 boston(europe_south@-57.9,41.2 -61.6,39.9 -66.6,37.8 -71.8,34.9 -75.8,31.9 -78.5,29.0 bahamas(gibraltar_north@-58.9,39.1 -67.6,39.1 -72.2,39.5 ambrose(gibraltar_south@-60.8,35.8 -65.4,34.7 -74.3,31.4 -78.5,28.95 bahamas(suez@-59.3,37.4 -67.6,37.9 -72.2,39.1 ambrose(cape_north@-61.3,33.2 -67.9,35.9 -72.4,38.7 ambrose(cape_south@-63.5,29.0 -72.4,29.6 -77.8,29.45 bahamas(mona@-67.9,18.0 -68.3,20.6 -70.0,26.5 -72.0,33.0 -73.0,38.1 jersey(windward@-74.8,18.2 -74.0,20.6 -73.5,25.5 -73.4,32.0 -73.6,37.0 jersey(freeport_bahamas@-78.73,26.54 -79.2,26.1 -79.6,24.9 -79.0,23.6 -77.0,22.6 -75.3,21.0 windward(caribbean@-79.6,17.0 -83.1,19.1 -84.7,20.1 yucatan@-85.75,21.6 -86.5,22.3 -88.4,23.6 mid_gulf(colombia@-81.8,17.6 -83.6,18.9 -84.9,20.0 yucatan(canal_east@-83.4,17.7 -84.4,19.0 -85.2,20.2 yucatan(canal_west@-108.8,17.7 -111.4,20.9 -114.3,24.6 -116.8,28.3 -118.2,31.5 catalina@-118.1,33.2 los_angeles@-118.41,34.02(korea_south@-132.9,39.0 -126.2,36.3 -122.4,33.75 -120.2,32.7 catalina(singapore_south@-131.6,36.3 -126.2,35.0 -122.5,33.3 -120.2,32.45 catalina(india_west@-130.9,34.9 -126.2,34.1 -122.6,32.95 -120.2,32.3 catalina(gulf_west@-130.2,33.5 -126.2,33.2 -122.7,32.6 -120.2,32.15 catalina(catalina -119.3,33.6 -121.0,34.4 -122.2,36.0 golden_gate@-123.0,37.65 -124.2,39.4 -124.9,42.0 -124.9,46.0 flattery@-124.95,48.42 juan_de_fuca@-123.4,48.25 -122.75,48.15 -122.45,47.9 seattle@-122.35,47.62(golden_gate san_francisco@-122.4,37.81(korea_middle@-132.9,41.0 -126.5,38.9 golden_gate(singapore_north@-132.5,49.2 -127.5,48.9 flattery(juan_de_fuca -123.2,48.5 -123.5,49.0 vancouver_bc@-123.07,49.3(new_orleans@-90.06,29.95 baton_rouge@-91.13,30.44 -91.55,31.1 -91.1,31.9 -90.95,32.6 -91.1,33.5 -90.7,34.45 memphis@-89.97,35.11 -89.65,36.1 cairo@-89.15,36.98 -89.45,37.3 -89.75,37.75 -90.2,38.3 wood_river@-90.08,38.86 -90.5,38.95 -90.65,39.7 -90.2,40.2 -89.6,40.7 -89.1,41.3 -88.1,41.5 chicago@-87.68,41.84(cairo -88.5,37.1 -88.0,37.75 -87.2,37.85 -86.4,38.05 -85.75,38.25 -85.2,38.7 cincinnati@-84.51,39.14 -83.7,38.68 catlettsburg@-82.6,38.42 -82.05,38.85 -81.55,39.3 -80.85,39.7 -80.65,40.25 pittsburgh@-80.16,40.51`.split(`(`),nT=[`houston@-95.39,29.79 beaumont@-94.15,30.08 -93.3,30.62 louisiana@-91.6,30.85 -89.6,31.65 -88.6,32.4 -87.4,33.05 -85.9,33.6 atlanta@-84.42,33.76 -83.2,34.25 -81.9,34.85 -80.9,35.4 greensboro@-79.82,36.09 -78.5,37.4 -77.7,38.55 baltimore@-76.61,39.3 philadelphia@-75.13,40.01 linden@-74.24,40.63`,`baton_rouge@-91.13,30.44 louisiana`,`atlanta -85.3,35.05 nashville@-86.78,36.17`,`philadelphia sinking_spring@-76.02,40.32 -77.0,40.3 -78.4,40.42 pittsburgh@-80.16,40.51 -80.7,40.9 -82.2,41.1 toledo@-83.58,41.66`,`linden -75.4,40.6 sinking_spring`,`linden -75.2,41.2 -76.0,42.1 -76.2,42.95 -77.6,43.05 buffalo@-78.86,42.89`,`houston -96.15,31.8 dallas@-96.77,32.79 -96.4,34.4 tulsa@-95.9,36.13 -94.2,37.05 -92.4,38.0 -90.3,38.75 -89.2,40.1 -88.2,41.2 hammond@-87.49,41.62`,`beaumont -93.7,32.4 little_rock@-92.36,34.73 -91.0,35.9 -89.6,37.2 -87.9,38.5 -87.3,39.8 griffith@-87.42,41.53`,`tulsa -94.4,35.4 little_rock`,`tulsa kansas_city@-94.74,39.12 -93.6,41.6 -93.3,43.6 minneapolis@-93.27,44.96`,`el_dorado@-96.86,37.82 -98.6,37.95 -100.4,38.45 -102.4,39.1 denver@-104.88,39.76`,`mckee@-101.82,36.02 -102.9,37.8 -103.9,38.85 denver`,`mckee -101.85,35.2 -104.0,33.4 el_paso@-106.43,31.85`,`houston -98.2,31.35 -100.3,32.0 odessa@-102.4,31.95 -104.6,31.75 el_paso -107.9,32.25 -109.3,32.2 -110.9,32.2 phoenix@-112.09,33.57`,`odessa -104.5,33.3 -106.9,35.2 -108.2,36.7 -109.5,38.6 -110.8,39.6 salt_lake_city@-111.93,40.78`,`casper@-106.32,42.84 -104.9,43.4 rapid_city@-103.22,44.07`,`billings@-108.55,45.79 -105.8,46.4 -102.8,46.9 -100.8,46.8 fargo@-96.83,46.86`,`billings -112.0,46.6 -114.0,46.9 -115.9,47.5 spokane@-117.43,47.67`,`salt_lake_city -112.4,42.9 -114.5,42.6 -116.2,43.6 -118.4,45.3 -119.1,46.2 spokane`,`salt_lake_city -112.6,39.6 -113.1,37.7 las_vegas@-115.26,36.23`,`los_angeles@-118.41,34.02 colton@-117.3,34.05 -115.5,33.2 -114.6,32.75 -113.0,33.0 phoenix`,`colton -117.0,34.9 las_vegas`,`san_francisco@-122.4,37.81 -121.4,38.6 -120.3,39.3 reno@-119.85,39.55`,`regina@-104.62,50.45 -102.6,49.2 -101.3,48.2 -99.0,47.6 fargo`,`calgary@-114.08,51.08 -112.8,49.7 -111.9,49.0 -111.3,47.5 -109.4,47.05 billings`],rT={rotterdam:[`europe_north`,`europe_south`],augusta:[`gibraltar_north`,`gibraltar_south`],yanbu:[`suez`],"jubail suez":[`suez`],"jamnagar suez":[`suez`],jubail:[`cape_north`,`cape_south`,`gulf_west`],jamnagar:[`cape_north`,`cape_south`,`india_west`],willemstad:[`mona`,`caribbean`],cartagena:[`windward`,`colombia`],ulsan:[`korea_south`,`korea_middle`],singapore:[`singapore_south`,`singapore_north`]},iT=6e3,aT=[[`canal_east`,`canal_west`],[`windward`,`canal_west`]],oT={rotterdam:`canal_west`,ulsan:`canal_east`},sT=(e,t=[])=>{let n=new Map,r=new Map,i=(e,t,n,i=!1)=>{for(let[a,o]of[[e,t],[t,e]])r.set(a,[...r.get(a)??[],[o,n,i]])};for(let t of e){let e=null;for(let r of t.split(` `)){let[a,o]=r.includes(`@`)?r.split(`@`):[r,r.includes(`,`)?r:``];if(o&&n.set(a,mn(...o.split(`,`).map(Number))),!n.has(a))throw Error(`The chain "${t.slice(0,40)}" uses "${a}" before it has a place.`);e&&i(e,a,Math.hypot(n.get(a)[0]-n.get(e)[0],n.get(a)[1]-n.get(e)[1])),e=a}}for(let[e,n]of t)i(e,n,iT,!0);return{at:n,links:r}},cT=null,lT=new Map;function uT(e,t,n,r=``){let i=`${e.id} ${r}>${t.id} ${n}`,a=lT.get(i);return a||lT.set(i,a=function(e,t,n,r){cT??={water:sT(tT,aT),land:sT(nT)};let{at:i,links:a}=n===`marine`?cT.water:cT.land,o=rT[`${e.id} ${r}`]??rT[e.id],s=new Map(n===`marine`&&o?[...o.map(e=>[e,0]),...oT[e.id]?[[oT[e.id],iT/2]]:[]]:[[e.id,0]]),c=new Map,l=new Map,u=new Map([...s].filter(([e])=>i.has(e)));for(;u.size;){let[e,n]=[...u].reduce((e,t)=>t[1]<e[1]?t:e);if(u.delete(e),c.set(e,n),e===t.id)break;for(let[t,r,i]of a.get(e)??[])c.has(t)||n+r>=(u.get(t)??1/0)||(u.set(t,n+r),l.set(t,[e,i]))}if(!c.has(t.id))return{legs:[function(e,t){let n=t[0]-e[0],r=t[1]-e[1];return Array.from({length:41},(t,i)=>{let a=i/40,o=.64*a*(1-a);return[e[0]+n*a-r*o,e[1]+r*a+n*o]})}(mn(e.lon,e.lat),mn(t.lon,t.lat))],isFar:!1,isKnown:!1};let d=[[]];for(let e=t.id;e;){d[0].unshift(i.get(e));let t=l.get(e);t?.[1]&&d.unshift([]),e=t?.[0]}return{legs:d.filter(e=>e.length>1).map(e=>_o(e,10)),isFar:!!o&&n===`marine`,isKnown:!0}}(e,t,n,r)),a}var dT=[`next`,`ranked`,`open`,`closed`],fT=`#93a4ae`,pT={next:{color:ir.product,width:3.4,opacity:1,evidence:`estimated`,glow:3},ranked:{color:ir.product,width:2,opacity:.72,evidence:`estimated`,glow:0},open:{color:fT,width:2,opacity:.8,evidence:`illustrative`,glow:0},closed:{color:fT,width:1.5,opacity:.4,evidence:`illustrative`,glow:0}},mT=7,hT=11,gT=8,_T=.05,vT=class{world;inputs;id=`sourcing`;object=new ga;lines=null;lanes=[];routes=[];constructor(e,t){this.world=e,this.inputs=t,t.on(`routes`,e=>this.set(e??[])),t.on(`pointed`,()=>this.style())}update(e){return this.object.visible=this.lanes.length>0,this.lines?.update(e,e.shown(this.id))??!1}labels(e){if(!this.lanes.length||e.shown(this.id)<.5)return[];let{to:t}=this.lanes[0].best,n=this.lanes[0].path.legs.at(-1).at(-1),r=new Set;return[{id:`market ${t.id}`,kind:`asset`,text:t.name,detail:`destination`,x:n[0],y:n[1],priority:W.selected,covers:[hT,hT,hT],strong:!0},...this.lanes.flatMap((t,n)=>{let{from:i,note:a,state:o}=t.best;if(o===`closed`&&!t.isLit)return[];let s=this.spotOf(t,e);if(!s||r.has(i.id)&&!t.path.isFar)return[];r.add(i.id);let c=t.path.isFar?4:mT;return[{id:`trip ${t.id}`,kind:`asset`,text:i.name,detail:a,x:s[0],y:s[1],covers:[c,c,c],priority:(t.isLit?W.selected:W.asset+90)-n,strong:t.isLit}]})]}pick(e,t,n){let r=n.shown(this.id)>.3?this.lines?.pick(e,t,n,gT):null,i=r&&this.lanes.find(e=>r.id.startsWith(`${e.id}|`));if(!r||!i)return null;let a=this.lanes.find(({path:e})=>e.legs.some(e=>e.some(([e,t])=>Math.hypot(e-r.x,t-r.y)<8)))??i;return{kind:`flow`,layer:this.id,id:a.best.id,x:r.x,y:r.y,distance:r.distance+3}}card({id:e}){let t=this.lanes.find(({routes:t})=>t.some(t=>t.id===e));if(!t)return null;let{best:{from:n,to:r},routes:i,path:a}=t,o=i.some(({state:e})=>e===`next`||e===`ranked`);return{title:`${n.name} to ${r.name}`,evidence:o?`estimated`:`illustrative`,rows:i.map(({name:e,value:t,detail:n})=>({name:e,value:t,detail:n})),note:a.isFar?`The path is illustrative. It starts beyond the map.`:`The path is illustrative.`}}list(e){return this.lanes.flatMap((t,n)=>{let r=this.spotOf(t,e),{id:i,from:a,to:o,note:s}=t.best;return r?[{hit:{kind:`flow`,layer:this.id,id:i,x:r[0],y:r[1],distance:0},name:`${a.name} to ${o.name}`,size:s,weight:1e9-n}]:[]})}dispose(){this.lines?.dispose()}set(e){this.routes=e;let t=new Map;for(let n of[...e].sort((e,t)=>dT.indexOf(e.state)-dT.indexOf(t.state))){let e=`${n.from.id}>${n.to.id} ${n.way} ${n.by??``}`,r=t.get(e);r?r.routes.push(n):t.set(e,{id:e,path:uT(n.from,n.to,n.way,n.by),routes:[n],best:n,isLit:!1})}let n=[...t.values()],r=n.length===this.lanes.length&&n.every((e,t)=>e.path===this.lanes[t].path);this.lanes=n,r||(this.lines?.dispose(),this.object.clear(),this.lines=n.length?new mr(this.drawn(),{world:this.world,order:2,bias:6}):null,this.lines&&this.object.add(this.lines.object)),this.style()}drawn(){let e=([e,t])=>[[e,t],[e+_T,t]],t={color:fT,width:1},n=this.lanes[0].path.legs.at(-1).at(-1);return[...this.lanes].reverse().flatMap(({id:n,path:r})=>[...r.legs.map((e,r)=>({id:`${n}|${r}`,points:e,...t})),...r.isFar?[]:[{id:`${n}|from`,points:e(r.legs[0][0]),...t}]]).concat({id:`market`,points:e(n),color:`#e6e9eb`,width:hT,casing:2})}style(){let e=this.inputs.get(`pointed`),t=t=>t.isChosen||e?.kind===`flow`&&e.id===t.id,n=this.routes.some(t);for(let e of this.lanes){e.isLit=e.routes.some(t);let r=pT[e.best.state],{legs:i,isFar:a}=e.path,o=n&&!e.isLit?.55:1,s={...r,width:r.width+(e.isLit?1.4:0),opacity:e.isLit?1:r.opacity*o,casing:1.5,glow:e.isLit?5:r.glow,flow:e.isLit||!n&&e.best.state===`next`?16:0};i.forEach((t,n)=>this.lines?.style(`${e.id}|${n}`,{...s,fade:[a&&n===0?70:n>0?40:0,n<i.length-1?40:0]})),this.lines?.style(`${e.id}|from`,{color:r.color,width:mT,opacity:s.opacity,casing:1.5})}}spotOf({path:e},{camera:t}){let{left:n,right:r,top:i,bottom:a}=t.padding,o=([e,o],s)=>{let c=t.screenOf(e,o,0);return c.depth>0&&c.x>n+s&&c.x<t.width-r-s&&c.y>i+s&&c.y<t.height-a-s},s=e.legs[0][0];return e.isFar?e.legs[0].find(e=>o(e,26))??null:o(s,0)?s:null}},yT=({world:e,inputs:t})=>[new vT(e,t)],bT=.01;function xT(e){return Object.entries(e?.stocks??{}).filter(([e])=>e in E0).map(([e,{base:t,scenario:n}])=>{let r=t>0?1-n/t:0;return{id:e,base:t,value:n,lost:r,isWarned:r>=bT}}).sort((e,t)=>t.lost-e.lost)}var ST=`↑`,CT=`↓`;function wT({base:e,value:t},n){let r=h(Math.abs(t-e),n),i=r.split(`.`)[1]?.length,a=/[1-9]/.test(r)?`${t<e?CT:ST} ${r}`:`no change`,o=`${a} from ${h(e,n,i)}`;return{main:v(t,n,i),by:o,second:`Scenario: ${o}`,brief:`Scenario: ${a}`,only:a}}function TT(e,t,n){return e==null||t===null||n===null||!(n>t)?null:(e-t)/(n-t)}var ET=(e,t)=>Math.min(Math.max(Math.floor(e+1e-6),0),t-1);function eE(e,t,n){let r=e[n]??null,i=e[n+1]??null;return r===null||i===null?r:r+(i-r)*Math.min(Math.max(t-n,0),1)}function tE({gauges:e,playback:t,scenario:n}){if(t){let{data:e,week:n}=t,r=ET(n,e.dates.length),i=e.dates[r];return i?{product:e.product,unit:e.unit,week:i,years:e.range_years,isPlaying:!0,items:e.stocks.map(e=>({id:e.id,level:eE(e.fill,n,r),average:eE(e.average_fill,n,r),value:e.values[r]??null,deviation:e.deviation_pct[r]??null,week:i,low:e.low,high:e.high,stock:null,cover:null,evidence:`observed`,ref:e.key?`series:${e.key}@${i}`:null,scenario:null}))}:null}if(!e)return null;let{product:r,unit:i,period:a,range_years:o}=e,s=!!n&&Object.keys(n.stocks).length>0;return{product:r,unit:i,week:a,years:o,isPlaying:!1,items:e.gauges.map(e=>{let t=n?.stocks[e.id],r=e.stock?e.fill:null;return{id:e.id,average:e.average_fill,value:e.stock?.value??null,deviation:e.stock?.deviation_pct??null,week:e.stock?.period??a,low:e.low,high:e.high,stock:e.stock,cover:e.cover,evidence:e.stock?am(e.stock.data_class):`observed`,ref:e.stock?.ref??null,level:t?TT(t.scenario,e.low,e.high)??r:r,scenario:t?{base:t.base,value:t.scenario,baseLevel:TT(t.base,e.low,e.high),day:n.day}:null,isBeside:s&&!t}})}}function nE({data:e,week:t},n){let r=ET(t,e.dates.length);return e.dates[r]!==n.week||e.product!==n.product||e.stocks.length!==n.items.length?!1:(e.stocks.forEach((e,i)=>{let a=n.items[i];a.level=eE(e.fill,t,r),a.average=eE(e.average_fill,t,r)}),!0)}var rE=`↑`,iE=`↓`;function aE(e,t=`whole`){if(e===null)return t===`whole`?`no 5-yr average`:`no average`;let n=h(Math.abs(e),`%`);return`${/[1-9]/.test(n)?`${e<0?iE:rE} `:``}${n}%${{whole:` vs 5-yr avg`,short:` vs avg`,tiny:``}[t]}`}function oE({value:e,deviation:t,scenario:n,week:r,isBeside:i},a,o=`whole`){if(n){let{main:t,second:i,brief:s,only:c}=wT(n,a),l=h(e,a),u=o===`whole`;return{main:t,least:c,second:u?i:s,third:e===null?u?`No stock is reported`:`None reported`:`Reported ${l}${u?` on ${m(r)}`:``}`}}return e===null?{main:`no data`}:{main:v(e,a),second:i?`Reported${o===`whole`?` on ${m(r)}`:``}`:aE(t,o)}}var sE=(e,t)=>e==null?`no data`:v(e,t,t===`MMbbl`?3:void 0),cE=({labels:e},t,n)=>e?.boxOf(t,n)??null,lE=-1e4;function uE(e,t,n,r,i){let a=cE(e,t,n);return!!a&&r>a.x0-3&&r<a.x1+3&&i>a.y0-2&&i<a.y1+2}var dE=19,fE=10.5,pE=12,mE=38,hE=8,gE={sides:30,high:68},_E=`P1`,vE=q(-73.7,36.9),yE=q(-73.9,30.9),bE=e=>`${Math.round(e*100)}%`,xE=class{id=`scenario`;object=new ga;world;inputs;engine;unhook;changes=[];limits=[];symbols=null;told=[];lone=[];written={key:``,list:[]};constructor({engine:e,world:t,inputs:n}){this.engine=e,this.world=t,this.inputs=n,this.unhook=[n.on(`scenario`,e=>this.read(e)),n.on(`gauges`,()=>{this.written.key=``})]}read(e){this.changes=xT(e),this.limits=[],this.build();let t=e?.limits.filter(e=>e.share>0&&e.kind!==`pipeline`)??[];t.length&&this.find(t,e)}async find(e,t){let n=await Promise.all([SE(`port`,e,_w(this.world)),SE(`terminal`,e,na(this.world))]);this.inputs.get(`scenario`)===t&&(this.limits=n.flat(),this.build())}build(){this.symbols?.dispose(),this.object.clear(),this.symbols=null,this.written.key=``;let{changes:[e],limits:t,world:n}=this;if(!e?.isWarned&&!t.length)return this.engine.invalidate();this.symbols=new pa(1+2*t.length),this.object.add(this.symbols.object);let[r,i]=e?CE(e.id):[0,0];this.symbols.set(0,{shape:`disc`,x:r,y:i,ground:n.ground(r,i),size:5,fill:ft,alarm:1,opacity:0}),t.forEach(({at:[e,t],share:r},i)=>{let a={shape:`ring`,x:e,y:t,ground:n.ground(e,t),size:dE,fill:null,opacity:0};this.symbols.set(1+2*i,{...a,outline:`#c3ced3`,width:1.4}),this.symbols.set(2+2*i,{...a,outline:ft,width:2.6,gap:1-r})}),this.engine.invalidate()}update(e){let{engine:t,changes:n,inputs:r}=this,i=r.get(`playback`)?0:e.shown(this.id);if(t.get(`regions`)?.warn(i>.5?n.filter(e=>e.isWarned).map(e=>e.id):[]),!i||!n.length&&!this.limits.length)return this.object.visible=!1,this.told=[],this.lone=[],!1;this.object.visible=!0;let a=t.get(`storage`),o=r.get(`measure`)?.isScenario&&t.get(`measure`)?.isWritten(e);this.told=o?[]:n.filter(({id:t})=>nm(t)&&!a?.tells(t,e));let{symbols:s}=this;if(!s)return!1;if(s.set(0,{opacity:this.told[0]===n[0]&&n[0]?.isWarned?1:0}),this.limits.length){let n=new Set([`ports`,`terminals`].flatMap(n=>e.shown(n)>.5?t.get(n)?.list?.(e)??[]:[]).map(({hit:e})=>`${e.kind} ${e.id}`));this.lone=this.limits.filter(({kind:e,id:t})=>!n.has(`${e} ${t}`)),this.limits.forEach((e,t)=>{let n=this.lone.includes(e);s.set(1+2*t,{opacity:n?.4:0}),s.set(2+2*t,{opacity:+!!n})})}return s.update(e,i)}labels(e){let{told:t,lone:n}=this,r=this.inputs.get(`gauges`)?.unit??`MMbbl`,i=this.isOverFigure(e),a=this.isPlain(e),o=a&&e.scale>=pr.large,s=this.plateAtSea(e)?.at??(a&&e.scale<.5?vE:void 0),c=`${a},${o},${i},${s},${r},${t.map(e=>e.id)},${n.map(e=>e.id)}`;return c===this.written.key||(this.written={key:c,list:[...t.map((e,t)=>{let{main:n,by:c,second:l}=wT(e,r),[u,d]=CE(e.id),{name:f}=E0[e.id],p=e.isWarned||void 0,m={id:e.id,kind:o?`figure`:`value`,mark:p&&`#e5484d`,x:u,y:d,chip:!a||void 0},h={text:`${f.split(`  `)[0]}  Scenario
${n}`,detail:c};return s&&e.id===_E?{...m,...h,x:s[0],y:s[1],leader:[u,d],priority:W.value+60}:i?{...m,...h,lift:mE,priority:W.value-1-t}:{...m,text:`${f}
${n}`,detail:l,lift:pE,priority:W.value+60-t,covers:p&&t===0?[hE,hE,hE]:void 0}}),...n.map(({id:e,name:t,share:n,at:[r,i]})=>({id:`limit ${e}`,kind:`asset`,text:t,detail:`Scenario: ${bE(n)} less capacity`,mark:ft,x:r,y:i,covers:[fE,fE,fE],priority:W.value}))]}),this.written.list}isOverFigure(e){return e.mix.flows>=.5||!!this.engine.get(`measure`)?.isWritten(e)}isPlain(e){return!this.isOverFigure(e)&&e.mix.fundamentals>=.5}plateAtSea(e){let t=e.mix.hex>=.5&&e.scale<2.4&&this.engine.get(`storage`)?.isWritten(e)?this.told.find(({id:e})=>e===_E):void 0;if(!t)return null;let{main:n,by:r}=wT(t,this.inputs.get(`gauges`)?.unit??`MMbbl`),i=e.scale<pr.whole?yE:vE,{x:a,y:o}=e.camera.screenOf(...i,0),s=Math.max(n.length*9,r.length*6.35)+gE.sides,{high:c}=gE;return{at:i,box:cE(this.engine,this.id,_E)??{x0:a-s/2,y0:o-c/2,x1:a+s/2,y1:o+c/2}}}names(e){return e.shown(this.id)>.35?this.told.map(({id:e})=>e):[]}pick(e,t,n){let r=this.told.find(({id:n})=>uE(this.engine,this.id,n,e,t)),[i,a]=r?CE(r.id):[0,0],o=r?{kind:`storage`,layer:this.id,id:r.id,x:i,y:a,distance:this.isPlain(n)?2:lE}:null,s=o?.distance===-1e4?null:this.symbols?.pick(e,t,n,3),c=s&&s.index>0?this.limits[s.index-1>>1]:void 0;return c&&this.lone.includes(c)?this.hitOf(c,s.distance):o}hitOf({kind:e,id:t,at:[n,r]},i){return{kind:e,layer:this.id,id:t,x:n,y:r,distance:i}}card({kind:e,id:t}){let n=this.inputs.get(`scenario`),r={evidence:`estimated`,source:TE};if(!n)return null;let i=this.limits.find(n=>n.kind===e&&n.id===t);if(i)return{...r,title:i.name,subtitle:e===`port`?`Port`:`Terminal`,rows:[{name:`Capacity in the scenario`,value:`${bE(i.share)} less`,detail:n.name}],note:`An assumption or result of the scenario, not an observation.`};let a=this.changes.find(e=>e.id===t),o=this.inputs.get(`gauges`)?.unit??`MMbbl`;return a?{...r,title:E0[t].title,subtitle:n.name,rows:EE(a,o),note:wE(n.day),period:n.day&&p(n.day)}:null}list({bounds:[e,t,n,r]}){let i=this.inputs.get(`gauges`)?.unit??`MMbbl`,a=([i,a])=>i>e&&i<n&&a>t&&a<r;return[...this.told.filter(({id:e})=>a(CE(e))).map(e=>{let{main:t,second:n}=wT(e,i),[r,a]=CE(e.id);return{hit:{kind:`storage`,layer:this.id,id:e.id,x:r,y:a,distance:0},name:`Stocks, ${E0[e.id].name.replace(`  `,` `)}`,size:`${t}, ${n}`,weight:e.value*1e5}}),...this.lone.filter(({at:e})=>a(e)).map(e=>({hit:this.hitOf(e,0),name:e.name,size:`Scenario: ${bE(e.share)} less capacity`,weight:1e6}))]}dispose(){for(let e of this.unhook)e();this.symbols?.dispose()}};async function SE(e,t,n){let r=new Map(t.filter(t=>t.kind===e).map(e=>[e.id,e.share])),i=[];for(let t of n){if(!r.size)break;let n=[];try{n=await t.read()}catch(e){console.error(e)}for(let{id:t,name:a,x:o,y:s,real:c}of n){let n=r.get(t);n!==void 0&&(r.delete(t),i.push({id:t,kind:e,share:Math.min(n,1),name:a,at:c??[o,s]}))}}return i}var CE=e=>nm(e)?Tp[e].at:E0[e].at,wE=e=>e?`Both model figures stand for ${p(e)}. They are not observations.`:`Model results, not observations. Both figures stand for the same day.`,TE=`BARREL scenario model`;function EE({base:e,value:t},n){return[{name:`Without the scenario`,value:sE(e,n)},{name:`With the scenario`,value:sE(t,n),detail:`${O(t-e,n,n===`MMbbl`?3:void 0)} ${n}, or ${O(e>0?(t/e-1)*100:null,`%`)}%`}]}var eD={wall:0,surface:1,glass:2,pointer:3,outline:4},tD=(so.inner+so.outer)/2,nD={from:.62,to:.9,sweep:1.5*Math.PI},rD=e=>yn.smoothstep(-e,-24,-11),iD=`
${rn}
attribute vec4 point;   // angle from the front, radius, height, part
attribute vec4 ahead;   // the next point of a line, and the side of the line
attribute float run;    // length along a line, in radii of the base
attribute vec4 aAt;     // x, y, ground at both levels
attribute vec4 aLevel;  // level, average, baseline; below -9 there is none
attribute vec2 aLook;   // growth, highlight
uniform float uKm, uRatio;
uniform vec2 uFacing;

varying vec3 vWorld;
varying vec4 vAt;       // angle from the front, radius, height, height in the range
varying vec2 vPlan;     // the same place on the ground plan: right, and away from the reader
varying float vRun;
flat varying vec4 vLevel;
flat varying vec3 vLook; // part, highlight, height of the surface

const float EMPTY = ${so.empty.toFixed(3)}, FULL = ${so.full.toFixed(3)};

vec3 spot(vec3 p) {
  vec2 q = mat2(uFacing.x, uFacing.y, -uFacing.y, uFacing.x) * vec2(sin(p.x), -cos(p.x)) * p.y;
  return vec3(aAt.xy + q * uKm, mix(aAt.z, aAt.w, uDetail) * uRelief + p.z * uKm * aLook.x);
}

void main() {
  int part = int(point.w + 0.5);
  bool isBlank = aLevel.x < -9.0;
  float level = clamp(aLevel.x, 0.0, 1.0), surface = mix(EMPTY, FULL, level);
  vec3 p = point.xyz;
  if (part == ${eD.surface}) p.z = surface;
  if (part == ${eD.pointer}) p.z += mix(EMPTY, FULL, clamp(aLevel.y, 0.0, 1.0));
  vWorld = spot(p);
  vAt = vec4(p, (p.z - EMPTY) / (FULL - EMPTY));
  vPlan = vec2(sin(p.x), -cos(p.x)) * p.y;
  vRun = run * uKm * uScale;
  vLevel = vec4(level, aLevel.yz, aLook.x);
  vLook = vec3(float(part), aLook.y, surface);
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
  if (part == ${eD.outline}) {
    vec4 next = projectionMatrix * viewMatrix * vec4(spot(ahead.xyz), 1.0);
    vec2 way = normalize((next.xy / next.w - gl_Position.xy / gl_Position.w) * uCanvas + 1e-5);
    gl_Position.xy += vec2(-way.y, way.x) * ahead.w * 1.15 * uRatio * 2.0 / uCanvas * gl_Position.w;
    vAt.x = ahead.w;
  }
  bool isLine = part == ${eD.outline};
  if (aLook.x <= 0.004 || isBlank != isLine || (part == ${eD.pointer} && aLevel.y < -9.0)) gl_Position = vec4(0.0, 0.0, 2.0, 1.0);
}`,aD=`
${rn}
uniform vec3 uTint, uMark, uAlarm, uSteel, uRoof, uInk, uLamp;
uniform vec2 uFacing;
uniform float uRatio, uAbove;
varying vec3 vWorld;
varying vec4 vAt;
varying vec2 vPlan;
varying float vRun;
flat varying vec4 vLevel;
flat varying vec3 vLook;

const float INNER = ${so.inner.toFixed(3)}, RIM = ${so.rim.toFixed(3)}, OPEN = ${so.open.toFixed(3)}, TALL = ${(so.full-so.empty).toFixed(3)};

/** Sunlight that comes over the rim to a point inside the tank, 0 to 1. \`p\` is on the ground plan, in radii of the tank. */
float sunOver(vec2 p, float z) {
  vec2 s = normalize(uSun.xy);
  float b = dot(p, s), way = (-b + sqrt(max(b * b + 1.0 - dot(p, p), 0.0))) * INNER, high = way * uSun.z / length(uSun.xy);
  return smoothstep(-0.03, 0.07, high - (RIM - z));
}

/** A line across the glass at a height in the range, \`wide\` pixels thick. On a dense screen one of them covers several dots, \`uRatio\` each way. */
float mark(float at, float wide) { return clamp(wide * 0.5 * uRatio + 0.5 - abs(vAt.w - at) / max(fwidth(vAt.w), 1e-5), 0.0, 1.0); }

/** The level, the average and a scenario as an arc round the roof, over its own colour. \`r\` is the distance from the middle, 0 to 1, and \`px\` one dot of the screen on that scale. */
vec3 dial(vec3 roof, float r, float px) {
  float t = atan(vPlan.x, vPlan.y) / ${nD.sweep.toFixed(4)} + 0.5, arc = px / (max(r, 0.2) * ${nD.sweep.toFixed(4)});
  float ring = smoothstep(-px, px, r - ${nD.from.toFixed(2)}) * smoothstep(-px, px, ${nD.to.toFixed(2)} - r) * smoothstep(-arc, arc, t) * smoothstep(-arc, arc, 1.0 - t);
  float isScenario = step(-9.0, vLevel.z), wet = clamp((vLevel.x - t) / arc + 0.5, 0.0, 1.0), slant = fract((t * ${nD.sweep.toFixed(4)} + r) * 6.0);
  vec3 color = mix(roof, vec3(0.012, 0.016, 0.020), ring * 0.9);
  color = mix(color, uTint * (isScenario > 0.5 ? 0.3 + 0.4 * smoothstep(0.45, 0.55, slant) : 0.62), ring * wet);
  float at = isScenario > 0.5 ? vLevel.z : clamp(vLevel.y, 0.0, 1.0), isMarked = step(-9.0, at) * step(${(nD.from-.05).toFixed(2)}, r) * step(r, ${(nD.to+.05).toFixed(2)});
  if (isScenario > 0.5) {
    float inside = step(min(vLevel.x, at), t) * step(t, max(vLevel.x, at));
    color = mix(color, mix(uMark * 0.6, uAlarm, step(vLevel.x, at)) * 0.8, ring * inside * smoothstep(0.45, 0.55, fract((t * ${nD.sweep.toFixed(4)} - r) * 9.0)) * 0.6);
    isMarked *= step(0.045, abs(r - ${((nD.from+nD.to)/2).toFixed(2)})); // The level without the scenario is a dashed line here too.
  } else if (vLevel.y < -9.0) isMarked = 0.0;
  float gap = abs(t - at) / arc;
  color = mix(color, vec3(0.004, 0.006, 0.008), isMarked * clamp(2.1 * uRatio + 0.5 - gap, 0.0, 1.0) * 0.7);
  return mix(color, uMark, isMarked * clamp(uRatio + 0.5 - gap, 0.0, 1.0));
}

void main() {
  int part = int(vLook.x + 0.5);
  vec2 plan = mat2(uFacing.x, uFacing.y, -uFacing.y, uFacing.x) * vPlan / max(length(vPlan), 1e-4); // Outward on the ground plan.
  vec3 eye = normalize(cameraPosition - vWorld), color;
  float alpha = 1.0, level = vLevel.x, isScenario = step(-9.0, vLevel.z);

  if (part == ${eD.wall}) {
    vec3 n = vec3(-plan, 0.0);
    float z = vAt.z, deep = (RIM - z) / INNER, over = max(z - vLook.z, 0.0);
    color = shade(uSteel, n, 1.0 / (1.0 + 0.55 * deep), sunOver(plan * 0.985, z));
    // The product lights the wall just above it, and a fine line marks each quarter of the range.
    color += uTint * 0.16 * exp(-over * 7.0);
    float quarter = abs(fract(vAt.w * 4.0 + 0.5) - 0.5) / max(fwidth(vAt.w * 4.0), 1e-5) / uRatio;
    color += uInk * 0.055 * clamp(1.0 - quarter, 0.0, 1.0) * step(0.02, vAt.w) * step(vAt.w, 1.01);
  } else if (part == ${eD.surface}) {
    // A steel roof floats on the liquid, as in most real tanks. So the only colour is the column of product behind the glass.
    float r = length(vPlan) / INNER, deep = (RIM - vAt.z) / INNER, px = max(length(fwidth(vPlan)) / INNER, 1e-5) * 0.7, turn = atan(vPlan.y, vPlan.x) / 6.2831853;
    // Its outer ring holds air, and ribs run from there to the drain in the middle.
    float spoke = abs(fract(turn * 12.0) - 0.5) / 12.0 * 6.2831853 * r / px, ring = r - 0.76;
    float tone = mix(0.66, 1.0, smoothstep(-px, px, ring));
    tone *= 1.0 - 0.30 * clamp(0.8 * uRatio + 0.5 - spoke, 0.0, 1.0) * step(0.14, r);
    tone *= 1.0 - 0.42 * clamp(uRatio + 0.5 - abs(ring) / px, 0.0, 1.0);
    tone *= mix(1.0, 1.5, smoothstep(0.12 + px, 0.12 - px, r));
    tone *= mix(1.0, 0.16, smoothstep(0.94 - px, 0.94 + px, r));
    color = shade(uRoof * tone, vec3(0.0, 0.0, 1.0), 1.0 / (1.0 + 0.30 * deep), sunOver(plan * r, vAt.z));
    // A pool of warm light from the lamp on the rim, behind on the right.
    vec2 lamp = vPlan - vec2(0.30);
    color += uLamp * tone * 0.11 * exp(-dot(lamp, lamp) * 9.0) / (1.0 + 0.5 * deep * deep);
    color += uTint * 0.5 * smoothstep(0.972, 0.99, r); // The product shows at the seal.
    if (uAbove > 0.0) color = mix(color, dial(color, r, px), uAbove);
  } else if (part == ${eD.glass}) {
    float t = vAt.w, side = vAt.x / OPEN, below = (level - t) * TALL;
    vec3 n = vec3(plan, 0.0);
    // Soft light of the evening sky in the glass, stronger towards the left edge.
    float shine = smoothstep(0.16, 0.0, abs(side + 0.70)) * 0.8 + smoothstep(0.07, 0.0, abs(side + 0.44)) * 0.35 + smoothstep(0.10, 0.0, abs(side - 0.80)) * 0.4;
    float rimLight = pow(1.0 - max(dot(n, eye), 0.0), 3.0);
    vec3 sky = uSkyColor * 0.7 + uSunColor * 0.12;
    vec3 body = uTint * (0.12 + 0.30 * exp(-max(below, 0.0) * 1.5)) * (1.0 - 0.38 * side * side);
    float px = max(fwidth(t), 1e-5), wet = clamp((level - t) / px + 0.5, 0.0, 1.0);
    if (isScenario > 0.5) {
      // An estimate is drawn in slanted lines, never as a plain body.
      float slant = fract((vAt.x * ${tD.toFixed(3)} + vAt.z) * 8.0), soft = fwidth(slant) * 1.2;
      body *= 0.62 + 0.5 * smoothstep(0.5 - soft, 0.5, slant) * smoothstep(1.0, 1.0 - soft, slant);
    }
    color = mix(sky * 0.5, body, wet);
    alpha = mix(0.05 + 0.10 * rimLight, 1.0, wet);
    color += sky * shine * mix(0.55, 0.09, wet);
    alpha = max(alpha, shine * 0.2);
    // The edge of the liquid.
    float skin = mark(level, 1.6);
    color = mix(color, uTint * 0.8 + 0.06, skin);
    alpha = max(alpha, skin);

    if (isScenario > 0.5) {
      // Between the two levels: what the scenario takes away, or adds.
      float lo = min(level, vLevel.z), hi = max(level, vLevel.z), falls = step(level, vLevel.z);
      float inside = step(lo + px * 1.5 * uRatio, t) * step(t, hi - px * uRatio);
      float slant = fract((vAt.x * ${tD.toFixed(3)} - vAt.z) * 11.0), line = smoothstep(0.42, 0.5, slant) * smoothstep(0.92, 0.84, slant);
      vec3 ink = mix(uMark * 0.6, uAlarm, falls);
      color = mix(color, ink * 0.8, inside * line * 0.55);
      alpha = max(alpha, inside * (0.16 + line * 0.5));
      // The level without the scenario comes from the model too, so it is a fine line of long dashes.
      float dash = step(0.3, fract(side * 2.5 + 0.15)), under = mark(vLevel.z, 3.4) * dash, base = mark(vLevel.z, 1.4) * dash;
      color = mix(color, vec3(0.004, 0.006, 0.008), under * 0.55 * (1.0 - base));
      color = mix(color, uMark, base);
      alpha = max(alpha, max(under * 0.5, base));
    } else if (vLevel.y > -9.0) {
      float at = clamp(vLevel.y, 0.0, 1.0), under = mark(at, 3.6), tick = mark(at, 1.5);
      color = mix(color, vec3(0.004, 0.006, 0.008), under * 0.55 * (1.0 - tick));
      color = mix(color, uMark, tick);
      alpha = max(alpha, max(under * 0.5, tick));
    }
  } else if (part == ${eD.pointer}) {
    color = uMark * 0.92;
  } else {
    // No data: a dashed outline, and nothing that could be read as a level.
    float on = smoothstep(0.0, 0.12, fract(vRun / 9.0)) * smoothstep(0.62, 0.5, fract(vRun / 9.0));
    color = uInk;
    alpha = on * (1.0 - smoothstep(0.35, 1.0, abs(vAt.x))) * 0.85 * vLevel.w;
  }
  color *= 1.0 + 0.22 * vLook.y;
  if (alpha < 0.004) discard;
  gl_FragColor = vec4(haze(color, vWorld.xy), alpha);
  #include <colorspace_fragment>
}`,oD=-99,sD=class{capacity;object;at;level;look;constructor(e){this.capacity=e;let t=new ia,{point:n,ahead:r,run:i,index:a}=function(){let e=[],t=[],n=[],r=[],{inner:i,outer:a,open:o,empty:s,full:c,rim:l}=so,u=(r,i,a,o,s=[0,0,0,0],c=0)=>(e.push(r,i,a,o),t.push(...s),n.push(c),n.length-1),d=(e,t,n,i,a,o,s)=>{let c=null;for(let l=0;l<=e;l++){let d=t+(n-t)*l/e,f=[u(d,i,a,s),u(d,i,o,s)];c&&r.push(c[0],f[0],f[1],c[0],f[1],c[1]),c=f}};d(30,o,2*Math.PI-o,i-.002,s,l-.04,eD.wall);let f=u(0,0,0,eD.surface),p=n.length;for(let e of[.5,.86,1])for(let t=0;t<48;t++)u(t/48*2*Math.PI,e*i,0,eD.surface);for(let e=0;e<48;e++){let t=(e+1)%48;r.push(f,p+e,p+t);for(let n of[0,48])r.push(p+n+e,p+n+48+e,p+n+48+t,p+n+e,p+n+48+t,p+n+t)}d(16,-o,o,tD,s,c+.035,eD.glass);for(let e of[-1,1]){let t=Math.cos(o)*tD+.05,n=Math.sin(o)*tD+.015,i=n=>[e*Math.atan2(n,t),Math.hypot(n,t)];r.push(u(...i(n),0,eD.pointer),u(...i(n+.11),.07,eD.pointer),u(...i(n+.11),-.07,eD.pointer))}let m=e=>{let t=0,n=null;e.forEach((i,a)=>{let o=e[a-1],s=e[a+1],c=([e,t])=>[Math.sin(e)*t,-Math.cos(e)*t];if(o){let[e,n]=c(o),[r,a]=c(i);t+=Math.hypot(r-e,a-n,i[2]-o[2])}let l=s??(o?[2*i[0]-o[0],i[1],2*i[2]-o[2]]:i),d=[u(...i,eD.outline,[...l,1],t),u(...i,eD.outline,[...l,-1],t)];n&&r.push(n[0],n[1],d[1],n[0],d[1],d[0]),n=d})},h=(e,t,n,r,i)=>m(Array.from({length:i+1},(a,o)=>[n+(r-n)*o/i,e,t]));h(a,l,0,2*Math.PI,48),h(a,so.base,-Math.PI/2,Math.PI/2,26);for(let e of[-1,1])m([[e*Math.PI/2,a,so.base],[e*Math.PI/2,a,l]]);let g=e=>[e*Math.PI/3,.96,0],_=e=>[(e+.5)*Math.PI/3,.96*Math.cos(Math.PI/6),0];for(let e of[-2,-1,0,1])m([g(e),_(e),g(e+1)]);let v=a+.03,y=.96-v*Math.tan(Math.PI/6),b=[Math.atan2(v,-y),Math.hypot(v,y),0];return m([g(2),b]),m([g(-2),[-b[0],b[1],0]]),{point:e,ahead:t,run:n,index:r}}();t.setAttribute(`point`,new dt(new Float32Array(n),4)),t.setAttribute(`ahead`,new dt(new Float32Array(r),4)),t.setAttribute(`run`,new dt(new Float32Array(i),1)),t.setIndex(a);let o=(n,r)=>{let i=new Tr(new Float32Array(e*r),r);return i.setUsage(un),t.setAttribute(n,i),i};this.at=o(`aAt`,4),this.level=o(`aLevel`,4),this.look=o(`aLook`,2),t.instanceCount=0,this.object=new hn(t,new ge({uniforms:{...U,uKm:{value:1},uRatio:{value:1},uAbove:{value:0},uFacing:{value:new gt(1,0)},uTint:{value:new R(`#1fa3b3`)},uMark:{value:new R(`#e9edee`)},uAlarm:{value:new R(ft)},uSteel:{value:new R(`#4a535a`)},uRoof:{value:new R(`#868d8e`)},uInk:{value:new R(`#a9b2b9`)},uLamp:{value:new R(tr.lamp)}},vertexShader:iD,fragmentShader:aD,side:2,transparent:!0,depthWrite:!0,blending:5,blendSrc:204,blendDst:205,blendSrcAlpha:200,blendDstAlpha:201})),this.object.frustumCulled=!1}set count(e){this.object.geometry.instanceCount=e}set tint(e){this.object.material.uniforms.uTint.value.set(e)}set(e,{x:t,y:n,ground:r,level:i,average:a,baseline:o,highlight:s,grow:c}){this.at.setXYZW(e,t,n,r.z0,r.z1),this.level.setXYZW(e,i??oD,a??oD,o??oD,0),this.look.setXY(e,c,s),this.at.needsUpdate=this.level.needsUpdate=this.look.needsUpdate=!0}update({camera:e},t,n){let{uniforms:r}=this.object.material;r.uKm.value=t,r.uRatio.value=U.uCanvas.value.x/e.width,r.uAbove.value=rD(e.view.pitch),r.uFacing.value.set(Math.cos(n),Math.sin(n))}dispose(){this.object.geometry.dispose(),this.object.material.dispose()}},cD={"--p-distillate":`#1fa3b3`,"--p-gasoline":`#c98a1e`,"--p-jet":`#9b82ea`,"--p-crude":`#c4683a`,"--p-ulsd":`#3d8fe0`,"--p-ethanol":`#7e9b2f`,"--p-resid":`#c06bc0`},lD=e=>cD[fs(e)]??`#8d98a1`,uD=({x:e,y:t})=>({x:e+1,y:t+1}),dD=8,fD=uD(et),pD=[uD(fr),uD(Se)],mD=(...e)=>e.flatMap(e=>[e,-e]),hD=[[0,...mD(3,6,9,12)],mD(15,18,21,24,27)],gD=(e,t,{x:n,y:r})=>e.x0<t.x1+n&&e.x1>t.x0-n&&e.y0<t.y1+r&&e.y1>t.y0-r,_D=(e,t)=>e.x0>t.x0&&e.x1<t.x1&&e.y0>t.y0&&e.y1<t.y1,vD=60;function yD(e,t,n){if(!e.length)return new Map;let[r,...i]=[...e].sort((e,t)=>e.free.length-t.free.length);for(let e of r.free){if(n.steps--<=0)return null;let a=i.map(({i:n,free:r})=>({i:n,free:r.filter(({box:n})=>!gD(n,e.box,t))})),o=a.every(({free:e})=>e.length)&&yD(a,t,n);if(o)return o.set(r.i,e)}return null}function bD(e,t,n,r=[]){let i=e.map(({usual:e,boxAt:r},i)=>{let a=[e,e===`left`?`right`:`left`];return{i,free:hD.flatMap(e=>a.flatMap(t=>e.flatMap(e=>{let n=r(t,e);return n?[{side:t,up:e,box:n}]:[]}))).filter(({box:e})=>_D(e,n)&&!t.some((t,n)=>n!==i&&gD(e,t,fD)))}}),a=new Map;for(let t of pD){let n=i.map(({i:e,free:n})=>({i:e,free:n.filter(({box:e})=>!r.some(n=>gD(e,n,t)))})).filter(({free:e})=>e.length).sort((e,t)=>e.free.length-t.free.length),o=yD(n,t,{steps:vD});for(;!o;)o=yD(n=n.slice(1),t,{steps:vD});if(o.size>a.size&&(a=o),a.size===e.length)break}return e.map(({usual:e},t)=>{let n=a.get(t);return n?{side:n.side,up:n.up,isFree:!0}:{side:e,up:0,isFree:!1}})}var xD=.28,SD=.12,CD=.25,wD=class{id=`storage`;object=new ga;engine;world;inputs;shells=new Co(`stockGroup`,12);contents=new sD(12);tethers=new ve(8,2);unhook=[];tanks=[];readings=null;withScenario=!0;hovered=null;isStale=!0;seen=``;worst=null;version=0;written={key:``,list:[]};measured=``;seated=``;cut=0;constructor({engine:e,world:t,inputs:n}){this.engine=e,this.world=t,this.inputs=n,this.contents.object.renderOrder=1,this.object.add(this.shells.object,this.contents.object,this.tethers.object);for(let e of[`gauges`,`scenario`])this.unhook.push(n.on(e,()=>this.refresh()));this.unhook.push(n.on(`playback`,e=>{!e||!this.readings?.isPlaying||!nE(e,this.readings)?this.refresh():this.aim()}),n.on(`selected`,()=>e.invalidate()),n.on(`pointed`,()=>e.invalidate()),e.on(`hover`,e=>this.hover(e?.kind===`storage`?e.id:null)))}hover(e){if(e===this.hovered)return;this.hovered=e;let t=this.inputs.get(`pointed`);this.engine.get(`regions`)?.point(e??(t?.kind===`region`?t.id:null)),this.engine.invalidate()}refresh(){let{inputs:e}=this,t=new Map(this.tanks.map(e=>[e.reading.id,e])),n=!this.readings;this.readings=tE({gauges:e.get(`gauges`),playback:e.get(`playback`),scenario:this.withScenario?e.get(`scenario`):null}),this.tanks=(this.readings?.items??[]).filter(({id:e})=>e in E0).map(e=>{let r=t.get(e.id),i=E0[e.id];return r?Object.assign(r,{reading:e}):{stand:i,side:i.side,rise:ED,isSeated:!0,rooms:[],reading:e,x:i.at[0],y:i.at[1],ground:{z0:0,z1:0},highlight:0,grow:0,footings:new Map,level:e.level===null?null:n?e.level:0,average:e.average,baseline:null,goal:{level:null,average:null,baseline:null}}}),this.readings&&(this.contents.tint=lD(this.readings.product));let[r]=this.withScenario?xT(e.get(`scenario`)):[];this.worst=r?.isWarned?r.id:null,this.version++,this.aim(),this.seen=``}aim(){for(let{goal:e,reading:t}of this.tanks)e.level=t.level,e.average=t.scenario?null:t.average,e.baseline=t.scenario?.baseLevel??null;this.isStale=!0,this.engine.invalidate()}update(e){let{scale:t,view:n,mix:r}=e,i=e.shown(this.id)*r.hex,a=e.shown(`scenario`)>.5;a!==this.withScenario&&(this.withScenario=a,this.refresh());let o=this.settle(e),s=-n.bearing*Math.PI/180,c=Er(t)/2,l=1-_a(t,xi),u=[t,n.bearing,i,this.tanks.length].join();if(u!==this.seen||this.isStale){this.seen=u,this.isStale=!1;let e=Er(t)/ao(t);this.tanks.forEach((n,r)=>{let{stand:a,reading:o,highlight:c,x:u,y:d}=n,f=n.level===null;this.stand(n,t),n.grow=i*(a.isRegion?l:1),this.contents.set(r,n),this.shells.set(r,{x:u,y:d,ground:n.ground,size:e,turn:s,highlight:c,lamps:+!f,to:f?1e-9:a.isRegion?xi:1e9,alarm:o.scenario&&this.worst===o.id?1:0})}),this.shells.count=this.contents.count=this.tanks.length,this.tie(c)}return this.contents.object.visible=i>.004&&this.tanks.length>0,this.contents.update(e,c,s),this.tethers.update(e,i),this.shells.update(e,i)||o}settle(e){let t=this.readings?.isPlaying??!1,n=e.animate&&!t?1-Math.exp(-e.dt/xD):1,r=e.animate?e.dt/SD:1,i=this.inputs.get(`selected`),a=this.inputs.get(`pointed`),o=!1,s=(e,t)=>e===t||(this.isStale=!0,e===null||t===null||Math.abs(t-e)<5e-4)?t:(o=!0,e+(t-e)*n);for(let e of this.tanks){let{goal:t,reading:{id:n}}=e;e.level=s(e.level,t.level),e.average=s(e.average,t.average),e.baseline=s(e.baseline,t.baseline);let c=i?.kind===`storage`&&i.id===n?1:this.hovered===n||a?.kind===`storage`&&a.id===n?.6:0;c!==e.highlight&&(this.isStale=!0,e.highlight=Math.abs(c-e.highlight)<=r?c:e.highlight+Math.sign(c-e.highlight)*r,o||=e.highlight!==c)}return o}stand({stand:e,ground:t,footings:n},r){let i=Math.log2(r)/CD,a=Math.floor(i),o=i-a,s=t=>{let r=n.get(t);return r||n.set(t,r=tv(this.world,e.at,2**(t*CD))),r},c=s(a),l=s(a+1);t.z0=c.z0+(l.z0-c.z0)*o,t.z1=c.z1+(l.z1-c.z1)*o}tie(e){this.tethers.start();for(let{stand:t,x:n,y:r,ground:i,level:a,highlight:o}of this.tanks){let s=a===null?.5:1+o;for(let[a,o]of t.sites??[])this.tethers.add(n,r,i,a,o,this.world.ground(a,o),s,Math.min(1,e*.92/Math.hypot(a-n,o-r)))}}isWritten(e){let{mix:t,shown:n}=e;return this.tanks.length>0&&n(this.id)*(t.hex+t.fundamentals)>.35&&(t.hex>=.5||!this.engine.get(`measure`)?.isWritten(e))}tells(e,t){return this.isWritten(t)&&this.tanks.some(n=>n.reading.id===e&&n.reading.scenario!==null&&(t.mix.hex<.5||n.grow>.5))}coverOf({scale:e,view:t},n){let r=Er(e)/2*e,i=t.pitch*Math.PI/180;return[r*.74,r*(Math.sin(i)*so.rim*(1-n)+Math.cos(i)*so.outer),r*(Math.sin(i)*so.rim*n+Math.cos(i)*.8)]}seat(e,t){let{camera:n,scale:r,detail:i,view:a}=e,{left:o,right:s,top:c,bottom:l}=n.padding,u=U.uRelief.value,d=this.tanks.filter(({grow:e})=>e>.5),f=this.engine.get(`scenario`)?.plateAtSea(e)??null,p=iO(r);if(this.measured!==`${this.version} ${p}`){this.measured=`${this.version} ${p}`;for(let e of this.tanks)e.rooms=rO.map(n=>oO(e.stand,e.reading,t,p,n))}let m=[a.x,a.y,r,a.bearing,a.pitch,n.groundZ,n.width,n.height,o,s,c,l,i,u,...f?Object.values(f.box).map(Math.round):[],...d.map(({reading:{id:e},rooms:t})=>`${e} ${t[0].wide} ${t[0].high}`)].join();if(m===this.seated)return;this.seated=m;let h=Er(r)/2,g=h*r*eO+nO,_=h*r*so.rim*Math.sin(a.pitch*Math.PI/180),[v,y,b]=this.coverOf(e,0),x=d.map(({x:e,y:t,ground:{z0:r,z1:a}})=>o=>n.screenOf(e,t,(r+(a-r)*i+h*so.rim*o)*u)),S=e=>d.map(({stand:t,rooms:n},r)=>({usual:t.side,boxAt:(t,i)=>{if(Math.abs(i)>1.5*_)return null;let a=n[e],{x:o,y:s}=x[r](i?ED+i/_:ED),c=t===`right`?o+g:o-g-a.wide;return{x0:c,y0:s-a.high/2,x1:c+a.wide,y1:s+a.high/2}}})),C=x.map(e=>{let{x:t,y:n}=e(0);return{x0:t-v,y0:n-y,x1:t+v,y1:n+b}}),w={x0:o+dD,y0:c+dD,x1:n.width-s-dD,y1:n.height-l-dD},T=[],E=-1;for(let e of p===`whole`?[0]:rO){let t=bD(S(e),C,w,f?[f.box]:[]),n=t.filter(({isFree:e})=>e).length;if(n>E&&(T=t,E=n,this.cut=e),E===d.length)break}T.forEach(({side:e,up:t,isFree:n},r)=>Object.assign(d[r],{side:e,rise:t?ED+t/_:ED,isSeated:n})),this.written.key=``}labels(e){let{readings:t}=this,{mix:n,scale:r,moving:i}=e,a=n.hex>=.5;if(!t||!this.isWritten(e))return TD;a&&!i&&this.seat(e,t.unit);let o=iO(r),s=!a&&r>=pr.large,c=this.inputs.get(`selected`),l=c?.kind===`storage`?c.id:this.hovered,u=[this.version,a,o,s,!a&&r<.5,l].join();if(u!==this.written.key&&(this.written={key:u,list:this.tanks.filter(({reading:{id:e}})=>a||nm(e)).map(({stand:e,side:n,isSeated:i,reading:c})=>{let{id:u,value:d,scenario:f}=c,p={align:n===`right`?`left`:`right`,to:e.isRegion?xi:void 0};return{id:u,kind:d===null&&!f?`note`:s?`figure`:`value`,...aO(e,c,t.unit,o,a?this.cut:0),strong:u===l||void 0,priority:W.value+(e.isRegion?40:20)-(i?0:15),...a?{x:e.at[0],y:e.at[1],...p}:function(e,t){let{at:n,aside:r}=Tp[e],i=r!==void 0&&t<.5,[a,o]=i?r:n;return{x:a,y:o,leader:i?n:void 0}}(u,r)}})}),a){let t=Er(r)/2,n=new Map(this.tanks.map(({reading:{id:e},rise:t})=>[e,t]));for(let i of this.written.list){let a=n.get(i.id);Object.assign(i,{z:t*so.rim*a,away:t*r*eO,covers:this.coverOf(e,a)})}}return this.written.list}card({id:e}){let t=this.tanks.find(({reading:t})=>t.id===e);return t&&this.readings?cO(t.stand,t.reading,this.readings,rD(this.engine.camera.view.pitch)>.5):null}pick(e,t,n){let r=n.mix.hex>=.5,i=null;for(let a of this.tanks){let{stand:o,grow:s,reading:{id:c}}=a;if(r?s<.5:!nm(c))continue;let l=r?this.gapTo(a,e,t,n):0,u=l<0?l*8:uE(this.engine,this.id,c,e,t)?2:1/0;if(u>=(i?.distance??1/0))continue;let[d,f]=r?o.at:Tp[c].at;i={kind:`storage`,layer:this.id,id:c,x:d,y:f,distance:u}}return i}gapTo({x:e,y:t,ground:{z0:n,z1:r}},i,a,{camera:o,scale:s,detail:c,view:l}){let u=Er(s)/2,d=U.uRelief.value,f=Math.max(Math.cos(l.pitch*Math.PI/180),.5),p=(n+(r-n)*c)*d,m=o.screenOf(e,t,p),h=o.screenOf(e,t,p+so.rim*u),g=u*o.scaleAt(m.depth),_=h.x-m.x,v=h.y-m.y,y=Math.min(1,Math.max(0,((i-m.x)*_+(a-m.y)*v)/(_*_+v*v||1))),b=Math.hypot(i-m.x-_*y,(a-m.y-v*y)/f)/so.outer,x=Math.hypot(i-m.x,(a-m.y)/f)/.9;return Math.min(b,x)/g-1}list(e){let{readings:t}=this,{mix:n,bounds:[r,i,a,o]}=e,s=n.hex>=.5;return!t||!s&&!this.isWritten(e)?[]:this.tanks.flatMap(({grow:e,stand:n,reading:c})=>{let{id:l,value:u}=c,[d,f]=s||!nm(l)?n.at:Tp[l].at;if((s?e<=.5:!nm(l))||d<r||d>a||f<i||f>o)return[];let{main:p,second:m,third:h}=oE(c,t.unit);return[{hit:{kind:`storage`,layer:this.id,id:l,x:d,y:f,distance:0},name:`Stocks, ${n.name.replace(`  `,` `)}`,size:[p,m,h].filter(Boolean).join(`, `),weight:(u??0)*1e5}]})}dispose(){for(let e of this.unhook)e();this.shells.dispose(),this.contents.dispose(),this.tethers.dispose()}},TD=[],ED=.45,eO=.88,tO={name:16,figure:15,second:14,third:15},nO=7,rO=[0,1,2],iO=e=>e>=pr.whole?`whole`:e>=pr.short?`short`:`tiny`;function aO({name:e,short:t},n,r,i,a){let{main:o,second:s,third:c,least:l}=oE(n,r,i);return a&&l?{text:`${t}  Scenario
${o}`,detail:a===1?l:void 0}:i===`tiny`&&s&&!c?{text:o,detail:`${t} ${s}`}:{text:`${i===`whole`?e:t}
${o}`,detail:c?`${s}
${c}`:s}}function oO(e,t,n,r,i){let{text:a,detail:o=``}=aO(e,t,n,r,i),[s,c=``]=a.split(`
`).reverse(),[l,u=``]=o.split(`
`),d=c?``:`${e.short} `;return{wide:Math.max(c.length*5.9,Math.max(s.length,v(t.high,n).length)*9,Math.max(l.length,d.length+aE(-99.9,r).length)*6.4,u.length*5),high:(c?tO.name:0)+tO.figure+(o||!c?tO.second:0)+(u?tO.third:0)}}function sO({isRegion:e},{level:t,scenario:n},r,i){return n?`${wE(n.day)} ${i?`The striped arc on the roof is the scenario, and the dashed line across it`:`The striped level is the scenario, and the dashed line across the glass`} is the level without it.`:t===null?`No figure is reported for this week, so the tank stays empty.`:`${i?`The ring on the roof fills clockwise, from the lowest week of ${r} years at the lower left to the highest at the lower right.`:`The bottom of the glass is the lowest week of ${r} years and the top is the highest.`} The pale line marks the 5-year average.${e?` The tank stands for the region, not for one site.`:``}`}function cO(e,t,{unit:n,years:r},i=!1){let{value:a,deviation:o,stock:s,low:c,high:l,average:u,scenario:d,week:f,evidence:m,ref:g}=t,_=d?null:t.cover,y=[];if(y.push(d?{name:`Reported stock`,value:sE(a,n),detail:a===null?void 0:`Week to ${p(f)}`}:{name:`Stock`,value:sE(a,n)}),d&&y.push(...EE(d,n)),s?.change!==null&&s?.change!==void 0&&y.push({name:`Change on the week`,value:`${O(s.change,n,n===`MMbbl`?3:void 0)} ${n}`}),o!==null&&y.push({name:`Against the 5-year average`,value:`${O(o,`%`)}%`,detail:s?.avg!==null&&s?.avg!==void 0?`The average for the same week is ${sE(s.avg,n)}.`:void 0}),c!==null&&l!==null){let e=function(e,t,n){return e===null||!(n>t)?null:`${Math.round(100*(e-t)/(n-t))}%`}(a,c,l),t=!d&&u!==null&&(u<0||u>1);y.push({name:`${r}-year range`,value:`${h(c,n,3)} to ${sE(l,n)}`,detail:`${e===null?``:`This week stands ${e} of the way up. `}${t?`The 5-year average lies ${u<0?`below`:`above`} this range, so its mark stops at the end.`:``}`.trim()||void 0})}if(_){let{label:e,region:n,days:r}=_,i=n!==t.id,a=typeof r.avg==`number`?` The average for the same week is ${v(r.avg,r.unit)}.`:``;y.push({name:i&&nm(n)?`${e}, all of ${Ep(n).replace(` `,`\xA0`)}`:e,value:v(r.value,r.unit),detail:`${r.note??``}${a}${r.data_class===`ESTIMATED`?` BARREL estimates it.`:``}`.trim()})}return{title:e.title,subtitle:e.isRegion?`${e.name.split(`  `)[1]}: stocks of the whole region`:e.subtitle,evidence:d?`estimated`:m,rows:y,note:sO(e,t,r,i),period:d?.day?p(d.day):f?`Week to ${p(f)}`:void 0,source:`EIA, Weekly Petroleum Status Report${_?.days.data_class===`ESTIMATED`?` and Petroleum Supply Monthly`:``}${d?`; ${TE}`:``}`,ref:g??void 0}}var lO=9,uO=9,dO=3,fO=7,pO=[6,12,4],mO=[],hO=.5,gO=class{engine;color;marks;plants=new Set;near=null;seen=null;rooms=mO;constructor(e,t,n=160){this.engine=e,this.color=t,this.marks=new pa(n,{casing:2.2,order:2})}get object(){return this.marks.object}choose(e){this.plants=new Set(e),this.near=this.seen=null}update(e,t){let n=this.engine.get(`refineries`),r=n?.stands,i=t*e.shown(`refineries`);if(!this.plants.size||!r||i<.004){this.marks.object.visible=!1,this.rooms=mO,this.seen=null;return}let a=n.labels();if(a!==this.seen){this.seen=a,this.near??=new Map(r.things.flatMap(({id:e,members:t},n)=>function(e,t){let n=e=>e.reduce((e,t)=>e+Math.max(t.capacity_bcd,1),0);return n(e.filter(e=>t.has(e.id)))/n(e)}(t,this.plants)>=hO?[[e,n]]:[]));let t=e.mix.hex<.5,i=new Map(a.map(e=>[e.id,e.covers])),o=[],s=0;for(let{hit:{id:a,x:c,y:l}}of n.list(e)){let n=this.near.get(a);if(n===void 0||s===this.marks.capacity)continue;let[u,d]=i.get(a)??pO;this.marks.set(s++,{shape:`ring`,outline:this.color,width:1.7,x:c,y:l,ground:r.at(n,e.scale),size:t?2*(u+dO):lO,shift:[0,t?0:d+uO]});let f=u+dO+2;o.push({id:`near ${a}`,kind:`note`,text:``,x:c,y:l,priority:W.asset-1,covers:t?[f,f,f]:[fO,d+uO+fO,1]})}this.marks.count=s,this.rooms=o}this.marks.update(e,i)}dispose(){this.marks.dispose()}};function _O(e){return e>=137?5:e>=113?4:e>=96?3:e>=83?2:e>=64?1:e>=34?0:-1}var vO=e=>e>0?`category ${e}`:e===0?`tropical storm`:`tropical depression`,yO=new Set([`HU`,`TS`,`SS`,`TD`,`SD`]);function bO({points:e},t){let n=new Map(t?.times.map((e,n)=>[e,t.status[n]]));return e.map(([e,t,r,i])=>({at:q(e,t),wind:r,time:i,category:yO.has(n.get(i)??`TS`)?_O(r):-1}))}var xO=1200,SO=e=>e.filter(({time:e})=>e.slice(11,16)===`00:00`),CO=e=>e.reduce((e,t)=>!e||t.wind>e.wind?t:e,void 0),wO=e=>`${new Date(e).toISOString().slice(11,16)} UTC`,TO=e=>`${m(e)}, ${wO(e)}`,EO=e=>`${p(e)}, ${wO(e)}`;function ek({points:e},t,n=100){let r=Math.PI/180;return t.flatMap(t=>{let i=111.32*Math.cos(t.lat*r),a=e.map(([e,n])=>[(e-t.lon)*i,(n-t.lat)*110.95]),o=1/0,s=``;return a.forEach(([t,n],r)=>{let[i,c]=a[r+1]??[t,n],l=i-t,u=c-n,d=Math.min(1,Math.max(0,-(t*l+n*u)/(l*l+u*u||1))),f=Math.hypot(t+l*d,n+u*d);f<o&&(o=f,s=e[d>.5?r+1:r][3])}),o<=n?[{site:t,km:o,time:s}]:[]}).sort((e,t)=>e.km-t.km)}var tk=[`#61737f`,`#7b8e9a`,`#98a7af`,`#b0bbbf`,`#c6cac7`,`#d9d7ce`,`#ebe5d8`],nk=[.8,1,1.3,1.6,1.9,2.3,2.7],rk=[.5,.62,.75,.8,.85,.9,.94],ik=[2.8,3.1,3.5,3.8,4.2,4.6,5],ak={x0:Math.min(...fi.map(([e])=>e)),x1:Math.max(...fi.map(([e])=>e)),y0:Math.min(...fi.map(([,e])=>e)),y1:Math.max(...fi.map(([,e])=>e))},ok=({at:[e,t]})=>e>ak.x0&&e<ak.x1&&t>ak.y0&&t<ak.y1,sk=[380,170],ck=100,lk=`#f7f2e6`,uk=27,dk=14.5,fk={name:16,date:9},pk={storm:.72,hurricane:.34},mk=3,hk=1900,gk=class{id=`storms`;object=new ga;engine;world;inputs;unhook;storms=[];lines=null;looks=new Map;dots=null;firstActive=0;nearby;facts=null;isAsked=!1;isStale=!0;hovered=null;marked=``;markedId=null;written=[];all={written:[],rooms:[],list:[]};bearing=0;constructor({engine:e,world:t,inputs:n}){this.engine=e,this.world=t,this.inputs=n,this.nearby=new gO(e,lk),this.object.add(this.nearby.object);let r=()=>{this.isStale=!0,e.invalidate()},i=()=>this.mark();this.unhook=[n.on(`storms`,r),n.on(`selected`,i),n.on(`pointed`,i),n.on(`refineries`,i),e.on(`hover`,e=>{this.hovered=e?.layer===this.id?e.id:null,i()})]}async ask(){this.isAsked=!0;try{let e=await us(`storms.json`);if(!e.ok)throw Error(`The storm tracks did not load (${e.status}).`);let{features:t}=await e.json();this.facts=new Map(t.map(({properties:e})=>[e.id,e])),this.isStale=!0,this.engine.invalidate()}catch(e){console.error(e),setTimeout(()=>{this.isAsked=!1,this.engine.invalidate()},1e4)}}build(){this.isStale=!1,this.clear();let{world:e}=this;this.storms=(this.inputs.get(`storms`)??[]).filter(({points:e})=>e.length).map(e=>{let t=bO(e,this.facts?.get(e.id)),n=CO(t),r=e.active?t.at(-1):n;return{track:e,fixes:t,top:n,name:e.name,year:n.time.slice(0,4),mark:r,anchor:r.at,lines:[]}}),this.storms.sort((e,t)=>e.top.wind-t.top.wind);let t=this.storms.filter(({track:e})=>e.active).map(({anchor:e})=>e),n=({at:[e,n]})=>t.every(([t,r])=>Math.abs(t-e)>sk[0]||Math.abs(r-n)>sk[1]);for(let e of[...this.storms].reverse())if(!e.track.active){let r=e.fixes.filter(ok);e.mark=CO(r.filter(n))??CO(r)??e.top,t.push(e.anchor=e.mark.at)}let r=this.storms.flatMap(e=>function(e){let t=[[]];for(let n of e){let e=t.at(-1).at(-1);e&&Math.hypot(n.at[0]-e.at[0],n.at[1]-e.at[1])>xO&&t.push([]),!e||e.at[0]!==n.at[0]||e.at[1]!==n.at[1]?t.at(-1).push(n):n.category>e.category&&(t.at(-1)[t.at(-1).length-1]=n)}return t.flatMap(e=>{if(e.length<2)return[];let t=[{category:e[0].category,points:[]}],n=0;for(let r of _o(e.map(({at:e})=>e),12)){if(t.at(-1).points.push(r),r!==e[n]?.at)continue;let{category:i}=e[n++];i!==t.at(-1).category&&n<e.length&&t.push({category:i,points:[r]})}return t.filter(({points:e})=>e.length>1)})}(e.fixes).map(({category:t,points:n},r)=>{let i=`${e.track.id}#${r}`,a=t+1,o={color:tk[a],width:nk[a],opacity:rk[a],casing:1.4};return e.lines.push(i),this.looks.set(i,o),{id:i,points:n,...o}}));this.lines=new mr(r,{world:e,bias:14,order:0});let i=this.storms.filter(({track:e})=>e.active),a=this.storms.flatMap(({track:e,fixes:t,mark:n})=>SO(t).filter(t=>!e.active||t!==n)),o=this.dotsFor(a.length+i.length);a.forEach(({at:[t,n],category:r},i)=>o.set(i,{shape:`disc`,x:t,y:n,ground:e.ground(t,n),size:ik[r+1],fill:tk[r+1]})),this.firstActive=a.length,i.forEach(({anchor:[t,n],fixes:r},i)=>{o.set(a.length+i,{shape:`storm`,x:t,y:n,ground:e.ground(t,n),size:uk,fill:lk,stretch:r.at(-1).category>0?pk.hurricane:pk.storm})}),this.object.add(this.lines.object),this.marked=``,this.mark()}dotsFor(e){return(!this.dots||this.dots.capacity<e)&&(this.dots?.object.removeFromParent(),this.dots?.dispose(),this.dots=new pa(Math.max(2*e,200),{casing:1.4,order:1}),this.object.add(this.dots.object)),this.dots.count=0,this.dots}mark(){let{inputs:e,engine:t}=this,n=e.get(`selected`),r=e.get(`pointed`),i=this.hovered??(r?.kind===`storm`?r.id:n?.kind===`storm`?n.id:null),a=this.storms.find(e=>e.track.id===i),o=a?`${i} ${e.get(`refineries`)?.refineries.length??0}`:null;if(o!==this.marked){this.marked=o,this.markedId=a?.track.id??null;for(let{lines:e}of this.storms)for(let t of e){let e=this.looks.get(t),n=a?.lines.includes(t);this.lines?.style(t,a?n?{opacity:1,width:e.width+.8,glow:5}:{opacity:e.opacity*.4,width:e.width,glow:0}:{...e,glow:0})}this.storms.filter(({track:e})=>e.active).forEach((e,t)=>this.dots?.set(this.firstActive+t,{highlight:+(e===a)})),this.nearby.choose(a?ek(a.track,e.get(`refineries`)?.refineries??[],ck).map(({site:e})=>e.id):[]),this.write(),t.invalidate()}}update(e){let t=e.shown(this.id);if(this.object.visible=t>0,!t)return!1;this.isAsked||this.ask(),this.isStale&&this.build();let n=this.lines.update(e,t);return this.dots.update(e,t),this.nearby.update(e,t),n}write(){this.written=this.storms.flatMap(e=>{let{track:{id:t,active:n},fixes:r,top:i,name:a,year:o,mark:s,anchor:[c,l]}=e,u=r.at(-1),d=this.markedId===t,f=Math.max(i.category,-1)+1;return[{id:t,kind:`asset`,text:n?a:`${a} ${o}`,x:c,y:l,strong:d||void 0,detail:n?`${v(u.wind,`kt`,0)}, ${TO(u.time)}`:`${vO(i.category)}, ${v(i.wind,`kt`,0)}`,priority:d?W.selected:n?W.value:(i.category>=mk?W.asset+100:W.city)+10*f,...n?{covers:[dk,dk,dk],chip:!0,mark:lk}:this.beside(r,s,fk.name)},...(d?SO(r):[]).filter(e=>e!==s).map(e=>({id:`${t} ${e.time}`,kind:`note`,text:m(e.time),x:e.at[0],y:e.at[1],priority:W.asset,...this.beside(r,e,fk.date)}))]})}beside(e,t,n){let r=t.at[0]>hk,i=function(e,t,n){let r=e.indexOf(t),[i,a]=e[Math.max(r-2,0)].at,[o,s]=e[Math.min(r+2,e.length-1)].at,c=n*Math.PI/180;return((o-i)*Math.cos(c)-(s-a)*Math.sin(c))*((o-i)*Math.sin(c)+(s-a)*Math.cos(c))<=0}(e,t,this.bearing)!==r;return{align:r?`right`:`left`,lift:i?n:-n,away:1}}labels({view:e}){let t=Math.round(e.bearing);t!==this.bearing&&(this.bearing=t,this.write());let{written:n,nearby:{rooms:r}}=this;return(n!==this.all.written||r!==this.all.rooms)&&(this.all={written:n,rooms:r,list:r.length?[...n,...r]:n}),this.all.list}hitOf({track:{id:e},anchor:[t,n]},r){return{kind:`storm`,layer:this.id,id:e,x:t,y:n,distance:r}}pick(e,t,n){for(let r of this.storms)if(r.track.active){let[i,a]=r.anchor,{z0:o,z1:s}=this.world.ground(i,a),c=n.camera.screenOf(i,a,(o+(s-o)*n.detail)*n.mix.hex);if(Math.hypot(c.x-e,c.y-t)<dk)return this.hitOf(r,0)}let r=this.lines?.pick(e,t,n,6),i=r&&this.storms.find(({track:e})=>r.id.startsWith(`${e.id}#`));return i?{...this.hitOf(i,r.distance+3),x:r.x,y:r.y}:null}path(e){return this.storms.filter(({track:t})=>t.id===e).map(({fixes:e})=>e.map(({at:e})=>e))}card({id:e}){let t=this.storms.find(({track:t})=>t.id===e);if(!t)return null;let n=this.inputs.get(`refineries`)?.refineries;return yk(t.track,t.fixes,this.facts?.get(e),n&&ek(t.track,n,ck).map(({site:e})=>e))}list({bounds:[e,t,n,r]}){return this.storms.filter(({fixes:i})=>i.some(({at:[i,a]})=>i>e&&i<n&&a>t&&a<r)).map(e=>{let{track:t,name:n,year:r,top:i}=e;return{hit:this.hitOf(e,0),name:t.active?`${n}, active`:`${n} ${r}`,size:`${vO(i.category)}, ${v(i.wind,`kt`,0)}`,weight:i.wind*(t.active?1e5:1e3)}})}clear(){this.lines?.dispose(),this.lines?.object.removeFromParent(),this.lines=null,this.looks.clear()}dispose(){for(let e of this.unhook)e();this.clear(),this.dots?.dispose(),this.nearby.dispose()}},_k=e=>e.charAt(0).toUpperCase()+e.slice(1),vk=`The map shows where the centre passed. It does not say whether any site was hit, damaged or shut.`;function yk({name:e,active:t,points:n,source:r},i,a,o){let s=CO(i),c=n.at(-1),l=n[0],u=[];t?u.push({name:`Wind`,value:v(c[2],`kt`,0),detail:_k(vO(_O(c[2])))},{name:`Last reported position`,value:`${h(Math.abs(c[1]),``,1)}° ${c[1]<0?`S`:`N`}, ${h(Math.abs(c[0]),``,1)}° ${c[0]<0?`W`:`E`}`}):u.push({name:`Highest wind`,value:v(s.wind,`kt`,0),detail:TO(s.time)}),a&&typeof a.min_pressure_mb==`number`&&!t&&u.push({name:`Lowest pressure`,value:v(a.min_pressure_mb,`mb`,0)});let d=(a?.landfalls??[]).filter(({time:e})=>e<=c[3]);for(let{time:e,wind_kt:t,category:n,state:r}of d.slice(-3))u.push({name:`Landfall${r?`, ${r}`:``}`,value:v(t,`kt`,0),detail:`${TO(e)}${n?`, category ${n}`:``}`});if(o){let e=o.reduce((e,t)=>e+t.capacity_bcd,0)/1e3;u.push({name:`Refineries within ${ck} km`,value:String(o.length),detail:o.length?`${v(e,`kb/d`,0)} of reported crude capacity. An open circle marks each.`:void 0})}return{title:e,subtitle:t?`Active system`:`${_k(vO(s.category))} at its strongest`,evidence:`observed`,rows:u,note:t?`This is the last report, not a forecast. ${vk}`:vk,period:t?EO(c[3]):`${m(l[3])} to ${p(c[3])}`,source:r}}var bk=e=>[new wD(e),new xE(e),new gk(e)],xk=class{grid;under;has;top;elev;rough;cover;relief;region;forest;urban;trees;tone;texture;words;reals;constructor(e,t,n=null){this.grid=e,this.under=n;let r=e.size;this.has=new Uint8Array(r),this.top=new Float32Array(r).fill(gi),this.elev=new Int16Array(r),this.rough=new Int16Array(r),this.cover=new Uint8Array(r),this.relief=new Uint8Array(r),this.region=new Uint8Array(r),this.forest=new Uint8Array(r),this.urban=new Uint8Array(r),this.trees=new Float32Array(r),this.tone=new Float32Array(r*3);for(let e=0;e<t.count;e++){let n=t.cell[e];this.has[n]=1,this.top[n]=t.top(e),this.elev[n]=t.elev[e],this.rough[n]=t.rough[e],this.cover[n]=t.cover[e],this.relief[n]=t.relief[e],this.region[n]=t.region[e],this.forest[n]=t.forest[e],this.urban[n]=t.urban[e]}this.paint();let i=e.rows*(n?2:1),a=new ArrayBuffer(e.cols*i*16);this.words=new Uint32Array(a),this.reals=new Float32Array(a),this.pack(),this.texture=new wa(this.words,e.cols,i,L,st),this.texture.internalFormat=`RGBA32UI`,this.texture.minFilter=this.texture.magFilter=B,this.texture.needsUpdate=!0}isWater(e){return this.cover[e]<=r_.lake}isLand(e){if(e<0)return!1;if(this.has[e])return!this.isWater(e);if(!this.under)return!1;let[t,n]=this.grid.center(e),r=this.under.grid.cellAt(t,n);return r>=0&&this.under.isLand(r)}isRugged(e){if(e<0)return!1;if(this.has[e])return!this.isWater(e)&&this.relief[e]>i_.flat;if(!this.under)return!1;let[t,n]=this.grid.center(e);return this.under.isRugged(this.under.grid.cellAt(t,n))}coveredBy(e){let{grid:t,words:n}=this,r=new Uint8Array(t.size);for(let n=0;n<r.length;n++){let i=e.grid.cellAt(...t.center(n));r[n]=i>=0&&e.has[i]?1:0}for(let e=0;e<r.length;e++)if(this.has[e]&&this.isWater(e))for(let t=0;t<6;t++){let i=this.near(e,t);this.isLand(i)&&!r[i]&&(n[e*4+3]|=1<<26+t)}return r}near(e,t){let{cols:n,rows:r}=this.grid,i=e/n|0,a=e-i*n,o=i&1,s=a+(t===0?1:t===3?-1:t===1||t===5?o:o-1),c=i+(t===0||t===3?0:t<3?1:-1);return s>=0&&s<n&&c>=0&&c<r?c*n+s:-1}isShore(e){return!!(this.words[e*4+3]&64512)}paint(){let{grid:e,has:t,top:n,cover:r,relief:i,forest:a,urban:o,elev:s,tone:c,trees:l}=this,u=new Float32Array(c.length),d=[0,0,0],f=(e,t)=>{for(let n=0;n<3;n++)d[n]+=(e[n]-d[n])*t};for(let n=0;n<t.length;n++){if(!t[n])continue;let c=r[n],l=a[n]/100,p=o[n]/100;if(f(Ek[c],1),c>r_.lake&&c!==r_.foreign){if(c===r_.grass||c===r_.crop||c===r_.shrub){let[t,r]=e.center(n),i=lA(t,r,130,62)*2-1;c===r_.grass&&f(tA,.75*Math.min(Math.max((-t-150)/750,0),1)),f(i<0?oA:sA,.55*Math.abs(i))}c===r_.deciduous||c===r_.evergreen||c===r_.mixed?f(eA,Math.max(0,.62-l)*.5):f(nA,l*.75),c!==r_.urban&&f(rA,Math.min(p*1.5,.4)),f(iA,i[n]===i_.peaks?.25:i[n]===i_.mountains?.1:0),f(aA,Math.min(Math.max((s[n]-1500)/2600,0),1)*.22)}u.set(d,n*3)}let[p,m,h]=wk,g=(this.under?2.2:4)/(3*e.width);for(let e=0;e<t.length;e++){if(!t[e])continue;let i=this.isWater(e),o=r[e]===r_.foreign,s=0,d=0,f=0,_=0,v=0,y=0,b=0;for(let c=0;c<6;c++){let l=this.near(e,c);if(l<0||!t[l]||this.isWater(l)!==i)continue;let p=n[l]-n[e];y+=p*Sk[c],b+=p*Ck[c],r[l]===r_.foreign===o&&(s+=u[l*3],d+=u[l*3+1],f+=u[l*3+2],_+=a[l],v++)}l[e]=(a[e]*.6+(v?_/v:0)*.4)/100;let x=v?.74:1,S=v?.26/v:0,C=1;if(!i){let t=-y*g,n=-b*g,r=Math.sqrt(t*t+n*n+1);C=1+.75*Math.max(-.55,Math.min(.7,(t*p+n*m+h)/(r*h)-1)),C*=.93+.14*cA(e,1)}let w=1+.05*(cA(e,2)-.5);c[e*3]=(u[e*3]*x+s*S)*C*w,c[e*3+1]=(u[e*3+1]*x+d*S)*C,c[e*3+2]=(u[e*3+2]*x+f*S)*C/w}}pack(){let{grid:e,has:t,words:n,reals:r,tone:i,top:a,cover:o,relief:s,region:c,urban:l,trees:u,under:d}=this,f=e=>Math.min(255,Math.round(255*Math.sqrt(Math.max(e,0))));for(let p=0;p<e.size;p++){let m=p*4;if(r[m]=a[p],t[p]){let e=this.isWater(p),r=0,d=0,h=0,g=0;for(let n=0;n<6;n++){let i=this.near(p,n);this.isLand(i)===e&&(h|=1<<n),this.isRugged(i)||(g|=1<<n),i<0||!t[i]||(r|=Math.min(15,Math.round(15*Math.sqrt(Math.max(a[i]-a[p],0)/16)))<<4*n,c[i]!==c[p]&&!this.isWater(i)&&!e&&(d|=1<<n))}n[m+1]=f(i[p*3])|f(i[p*3+1])<<8|f(i[p*3+2])<<16|o[p]<<24|s[p]<<28|Number(e)<<30|Number(o[p]===r_.foreign)<<31,n[m+2]=r|g<<24|1<<30,n[m+3]=c[p]|d<<4|h<<10|Math.round(u[p]*31)<<16|Math.round(Math.min(l[p]/70,1)*31)<<21}if(d){let[t,i]=e.center(p),a=d.grid.cellAt(t,i),o=m+e.size*4;r[o]=a<0?gi:d.top[a],n[o+1]=a<0?0:d.words[a*4+1]}}}},Sk=[0,1,2,3,4,5].map(e=>Math.cos(e*Math.PI/3)),Ck=[0,1,2,3,4,5].map(e=>Math.sin(e*Math.PI/3)),wk=[-.56,.45,.69],Tk=e=>{let{r:t,g:n,b:r}=new R(e);return[t,n,r]},Ek=Object.keys(r_).map(e=>Tk(e===`lake`?Eo.lake:e in sr?sr[e]:Eo.shelf)),eA=Tk(sr.grass),tA=Tk(`#3d3b33`),nA=Tk(sr.mixed),rA=Tk(sr.urban),iA=Tk(de.slate),aA=Tk(`#3e4142`),oA=Tk(`#2a312f`),sA=Tk(`#413f3a`);function cA(e,t){let n=Math.imul(e^t*0x9e3779b1,0x85ebca6b);return(((n=Math.imul(n^n>>>13,0xc2b2ae35))^n>>>16)>>>0)/4294967296}function lA(e,t,n,r){let i=(e,t)=>cA((e&1023)<<10|t&1023,r),a=e/n,o=t/n,s=Math.floor(a),c=Math.floor(o),l=uA(a-s),u=uA(o-c),d=i(s,c)*(1-l)+i(s+1,c)*l,f=i(s,c+1)*(1-l)+i(s+1,c+1)*l;return Math.min(Math.max((d*(1-u)+f*u-.2)/.6,0),1)}var uA=e=>e*e*(3-2*e);function dA(e){let t=new xk(e.coarse.grid,e.coarse),n=new xk(e.fine.grid,e.fine,t);return{large:t,small:n,covered:t.coveredBy(n)}}var fA={crop:0,grass:1,shrub:2,desert:3,canopy:4,wetland:5,urban:6,ice:7,rock:8,water:9},pA=Object.keys(fA),mA=512,hA=256,gA=`
uniform highp sampler2DArray uPatterns;
/** The pattern of each cover, in the order of \`COVER\`. */
const int COVER_PATTERN[15] = int[15](${[fA.rock,fA.water,fA.water,fA.water,fA.crop,fA.grass,fA.shrub,fA.desert,fA.canopy,fA.canopy,fA.canopy,fA.wetland,fA.urban,fA.ice,fA.rock].join(`, `)});

/** One kind of ground. \`wide\` is the width in km that the picture covers there, \`px\` is km per pixel. */
vec4 pattern(vec2 uv, int layer, float wide, float px) { return textureLod(uPatterns, vec3(uv, layer), log2(px * ${mA}.0 / wide) - 0.2); }
`;function _A(e,t,n){let r=t.getRenderTarget();t.setRenderTarget(e);let i=t.compileAsync(n,new he);return t.setRenderTarget(r),i}async function vA(e,t){let n=new cr(mA,mA,{type:fa,minFilter:B,magFilter:B,depthBuffer:!1}),r=new Uint8Array(hA*hA*4);for(let e=0;e<r.length;e++)r[e]=cA(e,7)*256;let i=new wa(r,hA,hA);i.needsUpdate=!0;let a={vertexShader:yA,depthTest:!1,depthWrite:!1},o=new Tt(2,2),s=new he,c=e=>{let t=new ea,n=new hn(o,e);return n.frustumCulled=!1,t.add(n)},l=pA.map(e=>c(new ge({...a,uniforms:{uDice:{value:i}},fragmentShader:`${xA}
${SA[e]}
void main() { gl_FragColor = vec4(pattern(vUv), 1.0); }`}))),u=c(new ge({...a,uniforms:{uShape:{value:n.texture}},fragmentShader:bA})),d=new ea;l.forEach(e=>d.add(e.children[0].clone())),d.add(u.children[0].clone()),await _A(n,e,d);let f=e.getRenderTarget();l.forEach((r,i)=>{e.setRenderTarget(n),e.render(r,s),t.texture.generateMipmaps=i===pA.length-1,e.setRenderTarget(t,i),e.render(u,s)}),e.setRenderTarget(f);for(let e of[...l,u])e.children[0].material.dispose();o.dispose(),n.dispose(),i.dispose()}var yA=`varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,bA=`
uniform sampler2D uShape;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  vec3 here = texelFetch(uShape, p, 0).rgb;
  float right = texelFetch(uShape, (p + ivec2(1, 0)) & 511, 0).r, up = texelFetch(uShape, (p + ivec2(0, 1)) & 511, 0).r;
  vec2 slope = clamp(vec2(here.r - right, here.r - up) * ${mA}.0, -1.0, 1.0);
  gl_FragColor = vec4(0.5 + 0.5 * clamp(here.g, -1.0, 1.0), 0.5 + 0.5 * slope, here.b);
}`,xA=`
uniform sampler2D uDice;
varying vec2 vUv;

/** Four numbers from 0 to 1 for one cell of a grid that repeats after n cells. */
vec4 dice(vec2 cell, vec2 n, int seed) {
  ivec2 c = ivec2(cell - n * floor(cell / n));
  return texelFetch(uDice, (c + seed * ivec2(37, 101)) & 255, 0);
}

/** Smooth noise from 0 to 1 with n cells across; it repeats at the edge. */
float noise(vec2 uv, vec2 n, int seed) {
  vec2 p = uv * n, i = floor(p), f = p - i;
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(dice(i, n, seed).r, dice(i + vec2(1.0, 0.0), n, seed).r, f.x), mix(dice(i + vec2(0.0, 1.0), n, seed).r, dice(i + 1.0, n, seed).r, f.x), f.y);
}
float cloud(vec2 uv, float n, int seed) {
  return 0.52 * noise(uv, vec2(n), seed) + 0.29 * noise(uv, vec2(2.0 * n), seed + 1) + 0.19 * noise(uv, vec2(4.0 * n), seed + 2);
}

/** Scattered points, n by n: distance to the nearest and to the second, in cells, and a number for the nearest. */
vec3 points(vec2 uv, float n, int seed) {
  vec2 p = uv * n, i = floor(p);
  vec3 best = vec3(9.0, 9.0, 0.0);
  for (int k = 0; k < 9; k++) {
    vec2 c = i + vec2(k % 3 - 1, k / 3 - 1);
    vec4 r = dice(c, vec2(n), seed);
    float d = distance(p, c + 0.12 + 0.76 * r.xy);
    best = d < best.x ? vec3(d, best.x, r.z) : vec3(best.x, min(best.y, d), best.z);
  }
  return best;
}
float dome(float d, float r) { return sqrt(max(1.0 - d * d / (r * r), 0.0)) * r; }
`,SA={crop:`
/** Start of strip i out of n, moved a little so that fields differ in width. */
float cut(float i, float n, float row, int seed) { return (i + 0.5 * (dice(vec2(i, row), vec2(n, 64.0), seed).r - 0.5)) / n; }
/** Which strip holds x, and the distance to its nearer edge. */
vec2 strip(float x, float n, float row, int seed) {
  float i = floor(x * n);
  i += x < cut(i, n, row, seed) ? -1.0 : x >= cut(i + 1.0, n, row, seed) ? 1.0 : 0.0;
  return vec2(i, min(x - cut(i, n, row, seed), cut(i + 1.0, n, row, seed) - x));
}
vec3 pattern(vec2 uv) {
  vec2 column = strip(uv.x, 4.0, 0.0, 11);
  float c = mod(column.x, 4.0);
  vec2 row = strip(uv.y, 5.0, c, 21);
  vec4 field = dice(vec2(c, row.x), vec2(4.0, 5.0), 31);
  float kind = field.x, way = field.y, edge = min(column.y, row.y);
  vec2 across = way < 0.42 ? vec2(1.0, 0.0) : way < 0.86 ? vec2(0.0, 1.0) : way < 0.93 ? vec2(0.707) : vec2(0.707, -0.707);
  float at = dot(uv, across), wide = kind < 0.5 ? 20.0 : 26.0;
  float furrow = abs(fract(at * wide) - 0.5) * 2.0, fine = abs(fract(at * wide * 4.0) - 0.5) * 2.0;
  float inside = smoothstep(0.002, 0.008, edge);
  float tone = kind < 0.16 ? 0.62 : kind < 0.36 ? 0.2 : kind < 0.62 ? -0.08 : kind < 0.84 ? -0.34 : -0.62;
  tone += 0.16 * (furrow - 0.5) + 0.12 * (fine - 0.5) + 0.3 * (cloud(uv, 5.0, 41) - 0.5);
  float hedge = field.z < 0.35 && row.y < column.y ? smoothstep(0.012, 0.006, row.y) : 0.0;
  return vec3(inside * (0.0035 + 0.0035 * field.w + 0.0014 * furrow + 0.0004 * fine) + 0.006 * hedge, mix(-0.75, tone, inside) - 0.5 * hedge, 0.0);
}`,grass:`
vec3 pattern(vec2 uv) {
  float swell = cloud(uv, 4.0, 51), stroke = noise(uv + 0.02 * swell, vec2(26.0, 84.0), 61), blade = noise(uv, vec2(64.0, 150.0), 62);
  return vec3(0.016 * swell + 0.0022 * stroke + 0.001 * blade, 1.1 * (swell - 0.5) + 0.34 * (stroke - 0.5) + 0.3 * (blade - 0.5), 0.0);
}`,shrub:`
vec3 pattern(vec2 uv) {
  float ground = cloud(uv, 5.0, 71);
  vec3 big = points(uv, 11.0, 81), little = points(uv, 24.0, 91);
  float a = big.z < 0.62 ? dome(big.x, 0.24 + 0.2 * big.z) / 11.0 : 0.0, b = little.z < 0.5 ? dome(little.x, 0.3) / 24.0 : 0.0;
  float bush = max(smoothstep(0.0, 0.006, a), smoothstep(0.0, 0.004, b));
  return vec3(0.012 * ground + 0.75 * max(a, b), mix(0.7 * (ground - 0.45), -0.55, bush), bush);
}`,desert:`
vec3 pattern(vec2 uv) {
  float bend = 0.10 * noise(uv, vec2(3.0), 101) + 0.05 * noise(uv, vec2(7.0), 102) + 0.012 * noise(uv, vec2(19.0), 103);
  float at = fract((uv.y + bend) * 9.0), ridge = at < 0.72 ? at / 0.72 : (1.0 - at) / 0.28;
  float small = fract((uv.y + bend * 1.3) * 45.0), wave = small < 0.65 ? small / 0.65 : (1.0 - small) / 0.35;
  float strong = smoothstep(0.32, 0.68, noise(uv, vec2(4.0), 111)), pale = cloud(uv, 4.0, 112);
  return vec3(0.018 * ridge * ridge * strong + 0.0017 * wave * (1.0 - 0.6 * strong), 0.65 * (pale - 0.5) + 0.36 * (ridge - 0.5) * strong + 0.12 * (wave - 0.5), 0.0);
}`,canopy:`
vec3 pattern(vec2 uv) {
  vec2 q = uv + 0.012 * vec2(noise(uv, vec2(12.0), 121), noise(uv, vec2(12.0), 122));
  vec3 a = points(q, 4.0, 131), b = points(q, 10.0, 141), c = points(q, 24.0, 151);
  float h = 0.30 * dome(a.x, 1.05) / 4.0 + 0.42 * dome(b.x, 0.92) / 10.0 + 0.5 * dome(c.x, 0.85) / 24.0;
  float gap = smoothstep(0.0, 0.22, b.y - b.x);
  return vec3(h, 0.5 * (a.z - 0.5) + 0.6 * (b.z - 0.5) + 0.4 * (c.z - 0.5) - 0.55 * (1.0 - gap), gap);
}`,wetland:`
vec3 pattern(vec2 uv) {
  vec2 q = uv + 0.05 * vec2(noise(uv, vec2(5.0), 161), noise(uv, vec2(5.0), 162));
  float low = cloud(q, 3.0, 171), creek = abs(noise(q, vec2(3.0), 172) - 0.5);
  float water = max(smoothstep(0.43, 0.385, low), smoothstep(0.035, 0.016, creek));
  float reed = noise(uv, vec2(110.0, 40.0), 181), tuft = points(uv, 26.0, 191).x;
  return vec3((1.0 - water) * (0.010 + 0.003 * reed + 0.006 * (1.0 - tuft)), mix(0.9 * (low - 0.55) + 0.5 * (reed - 0.5) - 0.3 * tuft, 0.0, water), water);
}`,urban:`
vec3 pattern(vec2 uv) {
  vec2 broad = uv * 5.0, minor = uv * 25.0, m = abs(fract(broad) - 0.5), s = abs(fract(minor) - 0.5);
  vec4 block = dice(floor(minor), vec2(25.0), 201), corner = dice(floor(minor * 2.0), vec2(50.0), 211);
  float busy = smoothstep(0.42, 0.66, cloud(uv, 3.0, 215)), avenue = smoothstep(0.462, 0.482, max(m.x, m.y)), street = smoothstep(0.38, 0.44, max(s.x, s.y));
  float park = step(block.x, 0.2 - 0.12 * busy), height = park > 0.5 ? 0.0 : block.x * block.x * (0.35 + busy), road = max(avenue, 0.75 * street);
  // Lamps: a loose chain along the avenues, and a few windows in the busy quarters.
  vec2 at = fract(minor * 2.0) - 0.3 - 0.4 * corner.yz;
  float chain = max(step(0.44, m.x), step(0.44, m.y)), lamp = smoothstep(0.17, 0.04, length(at));
  float lit = lamp * corner.w * max(chain * step(0.45, corner.x), step(0.9, corner.x) * (1.0 - park)) * mix(0.25, 1.0, busy);
  return vec3((1.0 - road) * (0.002 + 0.014 * height), mix(0.9 * (block.x - 0.45) + 0.35 * busy - 0.4 * park, -0.5, road), lit);
}`,ice:`
vec3 pattern(vec2 uv) {
  vec3 crack = points(uv + 0.02 * cloud(uv, 6.0, 221), 5.0, 231);
  float drift = cloud(uv, 3.0, 241), line = smoothstep(0.035, 0.0, crack.y - crack.x) * step(0.55, noise(uv, vec2(4.0), 242));
  return vec3(0.03 * drift - 0.004 * line, 0.5 * (drift - 0.5) - 0.5 * line, 0.0);
}`,rock:`
vec3 pattern(vec2 uv) {
  vec3 a = points(uv, 5.0, 251), b = points(uv + 0.02 * a.z, 13.0, 261);
  return vec3(0.05 * (1.0 - a.x) / 2.0 + 0.045 * (1.0 - b.x) / 4.0, 0.5 * (a.z - 0.5) + 0.45 * (b.z - 0.5) + 0.3 * (cloud(uv, 8.0, 271) - 0.5), 0.0);
}`,water:`
vec3 pattern(vec2 uv) {
  vec2 q = uv + 0.035 * vec2(noise(uv, vec2(5.0), 281), noise(uv, vec2(5.0), 282));
  float long_ = noise(q, vec2(9.0, 25.0), 291), short_ = noise(q, vec2(22.0, 58.0), 292), calm = cloud(uv, 3.0, 293);
  float crest = pow(1.0 - abs(2.0 * long_ - 1.0), 3.0), chop = pow(1.0 - abs(2.0 * short_ - 1.0), 4.0), strong = smoothstep(0.35, 0.7, calm);
  return vec3(0.006 * crest * strong + 0.0022 * chop, 0.9 * (calm - 0.5) + 0.3 * (crest - 0.4) * strong + 0.16 * (chop - 0.3), 0.0);
}`},CA=Math.round(2048*(G.y1-G.y0)/(G.x1-G.x0)),wA=9,TA=70,EA=160,ej=class{renderer;target=new cr(2048,CA,{minFilter:ca,magFilter:ca,generateMipmaps:!1,depthBuffer:!1});material=new ge({vertexShader:rj,fragmentShader:ij,depthTest:!1,depthWrite:!1,transparent:!0,blending:5,blendEquation:104,blendSrc:201,blendDst:201});scene=new ea;camera=new he;meshes={rivers:this.mesh(),sites:this.mesh(),groups:this.mesh()};ready;constructor(e){this.renderer=e,this.ready=_A(this.target,e,this.scene)}get texture(){return this.target.texture}draw({rivers:e,sites:t,groups:n}){e&&this.put(`rivers`,e.flatMap(tj)),t&&this.put(`sites`,t.map(({at:e,size:t})=>[e,e,TA*t,1])),n&&this.put(`groups`,n.map(e=>[e,e,EA,2]));let{renderer:r}=this,i=r.getRenderTarget(),a=r.getClearAlpha();r.setRenderTarget(this.target),r.setClearAlpha(0),r.clear(),r.render(this.scene,this.camera),r.setClearAlpha(a),r.setRenderTarget(i)}dispose(){for(let{geometry:e}of Object.values(this.meshes))e.dispose();this.target.dispose(),this.material.dispose()}mesh(){let e=new hn(new bt,this.material);return e.frustumCulled=!1,this.scene.add(e),e}put(e,t){let n=this.meshes[e],r=new Float32Array(t.length*16),i=new Float32Array(t.length*8),a=new Uint32Array(t.length*6);t.forEach(([e,t,n,o],s)=>{for(let a=0;a<4;a++)r.set([e[0],e[1],t[0],t[1]],s*16+a*4),i.set([n,o*4+a],s*8+a*2);a.set([0,1,2,2,1,3].map(e=>s*4+e),s*6)}),n.geometry.dispose(),n.geometry=new bt,n.geometry.setAttribute(`place`,new dt(r,4)),n.geometry.setAttribute(`kind`,new dt(i,2)),n.geometry.setIndex(new dt(a,1)),n.visible=t.length>0}};function tj({rank:e,points:t}){let n=[],r=wA*(e<=4?1:.72),i=t[0];return t.forEach((e,a)=>{a===0||a<t.length-1&&Math.hypot(e[0]-i[0],e[1]-i[1])<3||(n.push([i,e,r,0]),i=e)}),n}var nj=`
uniform sampler2D uClear;
uniform vec2 uSites;
/** What needs room near a point. x: a river, 1 in the water and 0 from ${wA} km on. y: a refinery or another site. z: a tank group. */
vec3 clearAt(vec2 world) { return textureLod(uClear, (world - ORIGIN) / WORLD, 0.0).rgb; }
/** 1 on the ground of a site or a tank group, 0 from \`times\` its radius on. \`margin\` widens it, in km. */
float siteIn(vec3 clear, float margin, float times) {
  vec2 km = (1.0 - clear.yz) * vec2(${TA}.0, ${EA}.0), r = uSites + margin;
  vec2 on = (1.0 - smoothstep(r * 0.95, r * times, km)) * step(0.004, clear.yz);
  return max(on.x, on.y);
}
`,rj=`
attribute vec4 place;  // both ends of a piece of river, or twice the middle of a site
attribute vec2 kind;   // reach in km; channel * 4 + corner
varying vec2 vAt;
flat varying vec4 vPlace;
flat varying vec2 vKind;
void main() {
  int code = int(kind.y), corner = code & 3;
  vec2 along = place.zw - place.xy, way = length(along) > 0.0 ? normalize(along) : vec2(1.0, 0.0);
  vec2 end = (corner & 1) == 0 ? place.xy - way * kind.x : place.zw + way * kind.x;
  vAt = end + vec2(-way.y, way.x) * kind.x * ((corner & 2) == 0 ? -1.0 : 1.0);
  vPlace = place;
  vKind = vec2(kind.x, float(code >> 2));
  gl_Position = vec4((vAt - vec2(${G.x0}.0, ${G.y0}.0)) / vec2(${G.x1-G.x0}.0, ${G.y1-G.y0}.0) * 2.0 - 1.0, 0.0, 1.0);
}`,ij=`
varying vec2 vAt;
flat varying vec4 vPlace;
flat varying vec2 vKind;
void main() {
  vec2 ab = vPlace.zw - vPlace.xy, ap = vAt - vPlace.xy;
  float t = clamp(dot(ap, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0), near = max(1.0 - distance(ap, ab * t) / vKind.x, 0.0);
  gl_FragColor = vec4(vKind.y == 0.0 ? near : 0.0, vKind.y == 1.0 ? near : 0.0, vKind.y == 2.0 ? near : 0.0, 0.0);
}`,aj=e=>Number.isInteger(e)?`${e}.0`:String(e),oj=({large:e,small:t})=>({uLarge:{value:e.texture},uSmall:{value:t.texture}}),sj=`
${rn}
uniform highp usampler2D uLarge, uSmall;

const vec2 ORIGIN = vec2(${aj(G.x0)}, ${aj(G.y0)});
const vec2 ORIGIN_FAR = vec2(${aj(G.x1)}, ${aj(G.y1)});
const float SEA_Z = ${aj(gi)};
const float LARGE_R = ${aj(hi.radius)}, SMALL_R = ${aj(_i.radius)};
const ivec2 LARGE_SIZE = ivec2(${hi.cols}, ${hi.rows}), SMALL_SIZE = ivec2(${_i.cols}, ${_i.rows});
/** Directions towards neighbours 0, 1 and 2. Neighbours 3, 4 and 5 lie opposite. */
const vec2 D0 = vec2(1.0, 0.0), D1 = vec2(0.5, 0.8660254), D2 = vec2(-0.5, 0.8660254);

/** Column and row of the hexagon under a point. The same steps as \`HexGrid.cellAt\`. */
ivec2 hexAt(vec2 p, float radius) {
  p -= ORIGIN;
  vec3 c = vec3(0.57735027 * p.x - p.y / 3.0, 0.0, p.y * 2.0 / 3.0) / radius;
  c.y = -c.x - c.z;
  vec3 r = floor(c + 0.5), d = abs(r - c);
  if (d.x > d.y && d.x > d.z) r.x = -r.y - r.z;
  else if (d.y <= d.z) r.z = -r.x - r.y;
  int row = int(r.z);
  return ivec2(int(r.x) + (row - (row & 1)) / 2, row);
}

vec2 hexCenter(ivec2 c, float radius) {
  return ORIGIN + radius * vec2(1.7320508 * (float(c.x) + 0.5 * float(c.y & 1)), 1.5 * float(c.y));
}

/** Column and row of neighbour k, anticlockwise from the east. */
ivec2 hexNext(ivec2 c, int k) {
  int odd = c.y & 1;
  int x = k == 0 ? 1 : k == 3 ? -1 : (k == 1 || k == 5) ? odd : odd - 1;
  int y = (k == 0 || k == 3) ? 0 : k < 3 ? 1 : -1;
  return c + ivec2(x, y);
}

bool inGrid(ivec2 c, ivec2 size) { return c.x >= 0 && c.y >= 0 && c.x < size.x && c.y < size.y; }
uvec4 largeCell(ivec2 c) { return inGrid(c, LARGE_SIZE) ? texelFetch(uLarge, c, 0) : uvec4(0u); }
uvec4 smallCell(ivec2 c) { return inGrid(c, SMALL_SIZE) ? texelFetch(uSmall, c, 0) : uvec4(0u); }
/** Height and tone of the large hexagon under the middle of a small one. */
uvec4 underSmall(ivec2 c) { return texelFetch(uSmall, c + ivec2(0, SMALL_SIZE.y), 0); }

// Reading one texel. \`cells.ts\` describes the layout.
bool exists(uvec4 cell) { return (cell.z >> 30 & 1u) == 1u; }
float topOf(uvec4 cell) { return uintBitsToFloat(cell.x); }
vec3 toneOf(uvec4 cell) { vec3 c = vec3(uvec3(cell.y, cell.y >> 8, cell.y >> 16) & 255u) / 255.0; return c * c; }
int coverOf(uvec4 cell) { return int(cell.y >> 24 & 15u); }
int reliefOf(uvec4 cell) { return int(cell.y >> 28 & 3u); }
bool isWater(uvec4 cell) { return (cell.y >> 30 & 1u) == 1u; }
bool isForeign(uvec4 cell) { return (cell.y >> 31) == 1u; }
int regionOf(uvec4 cell) { return int(cell.w & 15u); }
uint bordersOf(uvec4 cell) { return cell.w >> 4 & 63u; }
uint shoreOf(uvec4 cell) { return cell.w >> 10 & 63u; }
/** For a large tile of sea: its shore along land that stays large, because it is abroad. */
uint largeShoreOf(uvec4 cell) { return cell.w >> 26; }
/** Edges on which the neighbour has no hills, so a range ends there. */
uint endsOf(uvec4 cell) { return cell.z >> 24 & 63u; }
float treesOf(uvec4 cell) { return float(cell.w >> 16 & 31u) / 31.0; }
float townOf(uvec4 cell) { return float(cell.w >> 21 & 31u) / 31.0; }
/** How far neighbours 0 to 2, or 3 to 5, stand above this tile, in km. */
vec3 risesOf(uint bits) { vec3 q = vec3(uvec3(bits, bits >> 4, bits >> 8) & 15u) / 15.0; return q * q * ${aj(16)}; }
vec3 flagsOf(uint bits) { return vec3(uvec3(bits, bits >> 1, bits >> 2) & 1u); }

/** The step from large to small hexagons, eased. Small tiles start one after another, by \`seed\`. */
float settle(float seed) {
  float t = clamp(uDetail * 1.35 - seed * 0.35, 0.0, 1.0);
  return t * t * (3.0 - 2.0 * t);
}

float random(uvec2 c, uint use);
/** Top of a small tile now, while hexagons change size: it starts at the height of the large one. */
float smallTop(ivec2 c, uvec4 cell) {
  return uDetail < 1.0 ? mix(topOf(underSmall(c)), topOf(cell), settle(random(uvec2(c), 3u))) : topOf(cell);
}

/** Real height in km where thin snow begins. It falls towards the north. Alaska and Hawaii have frames of their own. */
float snowLine(vec2 p) {
  if (p.x < -2270.0 && p.y < 880.0) return p.y > 220.0 ? 1.5 : 3.9;
  float latitude = 23.0 + (p.y - p.x * p.x / 13200.0) / 111.0;
  return 3.78 - 0.105 * (latitude - 37.0);
}

/**
 * The model has no hard edge: its outermost strip fades into the dark. In the west there is only sea, which runs on.
 * On the way to a flat mode high land still stands above the flat map. It fades as fast as the two sheets of that map,
 * water and land, cover the plains.
 */
vec3 fadeOut(vec3 color, vec2 world) {
  vec2 far = ORIGIN_FAR - world;
  return mix(uHazeColor, color, smoothstep(-60.0, 330.0, min(far.x + 120.0, min(far.y, world.y - ORIGIN.y))) * uRelief * uRelief);
}

float random(uvec2 c, uint use) {
  uint h = (c.x * 0x9e3779b1u) ^ (c.y * 0x85ebca6bu) ^ (use * 0xc2b2ae35u);
  h = (h ^ (h >> 15)) * 0x2c1b3c6du;
  h = (h ^ (h >> 12)) * 0x297a2d39u;
  return float(h ^ (h >> 15)) / 4294967295.0;
}
`,cj=2048,lj=Math.round(cj*(G.y1-G.y0)/(G.x1-G.x0)),uj=[2,4,8,16],dj=e=>10.5*(1+.55*uA(Math.min(Math.max(Math.log(e/5)/Math.log(2.4),0),1)));function fj(e,t){let n=dj(e),r=uj.find(r=>e*t/r<n)??uj.at(-1);return r===uj[0]?{n:r,split:1}:{n:r,split:uA(Math.min(Math.max((e*t/r/n-.5)/.25,0),1))}}var pj=e=>.15+.7/e,mj=(e,t,n)=>({uHeights:{value:e},uLie:{value:t},uClear:{value:n},uTaller:{value:1},uFacets:{value:new gt(6,2)},uRanges:{value:1},uTrees:{value:0},uSites:{value:new gt}});async function hj(e){let t=await cs(`hex/heights.webp`);if(!t.ok)throw Error(`Could not load the heights of the mountains (${t.status}).`);e.image=await createImageBitmap(await t.blob(),{imageOrientation:`flipY`,colorSpaceConversion:`none`,premultiplyAlpha:`none`}),e.needsUpdate=!0}async function gj(e,t,n){let r=new ge({uniforms:{uHeights:{value:t},uSun:U.uSun},vertexShader:yj,fragmentShader:bj,depthTest:!1,depthWrite:!1}),i=new Tt(2,2),a=new hn(i,r),o=new ea().add(a),s=new he;a.frustumCulled=!1,await Promise.all([hj(t),_A(n,e,o)]);let c=e.getRenderTarget();e.setRenderTarget(n),e.render(o,s),e.setRenderTarget(c),i.dispose(),r.dispose()}var _j=`
uniform sampler2D uHeights;
const vec2 WORLD = vec2(${aj(G.x1-G.x0)}, ${aj(G.y1-G.y0)});
/** Real height in km, \`p\` counted from the south-west corner. Each step of \`lod\` averages twice as wide, from 2 km on. */
float height(vec2 p, float lod) { return textureLod(uHeights, p / WORLD, lod).r * ${aj(4.4)}; }
`,vj=`
${_j}

/** A smooth mean of sixteen pixels, from four reads between them (a cubic B-spline). */
vec4 smoothly(sampler2D picture, vec2 uv) {
  vec2 size = vec2(textureSize(picture, 0)), p = uv * size - 0.5, f = fract(p), g = 1.0 - f;
  vec2 a = g * g * g / 6.0, b = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0, d = f * f * f / 6.0, low = a + b, high = 1.0 - low;
  vec2 one = (p - f - 0.5 + b / low) / size, two = (p - f + 1.5 + d / high) / size;
  return low.y * (low.x * textureLod(picture, one, 0.0) + high.x * textureLod(picture, vec2(two.x, one.y), 0.0))
    + high.y * (low.x * textureLod(picture, vec2(one.x, two.y), 0.0) + high.x * textureLod(picture, two, 0.0));
}

${nj}
uniform sampler2D uLie;
uniform float uTaller, uRanges, uTrees;
uniform vec2 uFacets;
float realAt(vec2 world, float lod) { return height(world - ORIGIN, lod); }
/** Light that is left on the ground of a wood. \`trees\` is the share of ground under trees. */
float floorLight(float trees) { return 1.0 - 0.42 * uTrees * smoothstep(0.12, 0.62, trees); }

/** Real slope to the east and to the north, share of the sun that arrives (0 in the shadow of a range), openness to the sky. */
vec4 lieOf(vec4 v) { return vec4((v.xy * 2.0 - 1.0) * ${aj(.36)}, mix(1.0, v.z, uRanges), v.w); }
/** For corners: one quick read. */
vec4 lieAt(vec2 world) { return lieOf(textureLod(uLie, (world - ORIGIN) / WORLD, 0.0)); }
/** 1 from the scale on at which a pixel of the light picture covers several on the screen. */
float closeUp() { return smoothstep(1.6, 2.4, uScale); }
/** For a flat surface: the mean over a pixel from far away, and without squares close up. */
vec4 lieSeen(vec2 world) {
  vec2 uv = (world - ORIGIN) / WORLD;
  float near = closeUp();
  vec4 v = near < 1.0 ? texture(uLie, uv) : vec4(0.0);
  return lieOf(near > 0.0 ? mix(v, smoothly(uLie, uv), near) : v);
}

/**
 * Spurs and gullies that run down a slope: 1 on a spur, 0 in a gully. The heights in the picture are too coarse for them.
 * Every cell of a net draws its own stripes along the slope, and neighbours blend. \`wide\` is the way between two spurs in km.
 */
float spursAt(vec2 p, vec2 slope, float wide) {
  vec2 side = vec2(-slope.y, slope.x) / max(length(slope), 1e-4), q = p / (1.4 * wide), cell = floor(q), sum = vec2(1e-5, 0.0);
  for (int k = 0; k < 9; k++) {
    vec2 c = cell + vec2(k % 3 - 1, k / 3 - 1);
    uvec2 id = uvec2(ivec2(c) + 8192);
    vec2 d = q - c - vec2(random(id, 61u), random(id, 62u));
    float a = 8.7964594 * dot(d, side);
    sum += exp(-2.5 * dot(d, d)) * vec2(cos(a), sin(a));
  }
  return 1.0 - abs(atan(sum.y, sum.x)) / 3.1415927;
}

/**
 * Height in km of the mountains on one tile. What stands above the land around it is drawn taller. The mountain sinks into
 * its tile towards the sides where the range ends, along rivers and around sites. \`at\` is the place from the middle of
 * the tile, \`ground\` the height of its flat top, \`facet\` the side of a facet in km.
 */
float sheetAt(vec2 world, vec2 at, float radius, uint ends, float ground, float facet) {
  float lod = max(log2(facet / 2.0) - 0.4, 0.0), near = smoothstep(3.0, 2.0, facet), low = ground - 0.6, around = realAt(world, 5.0), h = realAt(world, lod);
  // The picture holds heights in steps of 17 m. On low hills these would show as terraces, so there the smooth mean counts.
  float even = max(near, smoothstep(9.0, 5.0, facet) * smoothstep(0.55, 0.2, abs(h - around)));
  if (even > 0.0) h = mix(h, smoothly(uHeights, (world - ORIGIN) / WORLD).r * ${aj(4.4)}, even);
  // Ridges and valleys get more edge than the picture keeps, so a range has spurs and not only a back. A lone summit gets no
  // more than a ridge, or it would be a needle.
  h += clamp(0.65 * (h - realAt(world, lod + 1.7)), -0.17, 0.17);
  if (near > 0.0) {
    // Large spurs first. Close up, small ones run down their sides.
    vec2 slope = lieAt(world).xy;
    float steep = smoothstep(0.015, 0.14, length(slope));
    for (int i = 0; i < (facet < 1.3 ? 2 : 1); i++) {
      float wide = i == 0 ? 6.0 : 2.6;
      h += steep * 0.043 * wide * (1.0 - smoothstep(0.25 * wide, 0.5 * wide, facet)) * (spursAt(world + 311.0 * float(i), slope, wide) - 0.5);
    }
  }
  // Low ranges such as the Appalachians get a larger share than high ones, or nobody would see them.
  // The first half km stays in the tile: a hill that hardly rises would only be a stain on it.
  float rise = h - around, z = 8.0 * (h + rise * (uTaller + 1.9 * exp(-rise * rise / 0.13))) - 0.5;
  vec3 out_ = vec3(dot(at, D0), dot(at, D1), dot(at, D2)) / (radius * 0.8660254);
  vec3 a = mix(vec3(1.0), smoothstep(0.0, 0.8, 1.0 - out_), flagsOf(ends)), b = mix(vec3(1.0), smoothstep(0.0, 0.8, 1.0 + out_), flagsOf(ends >> 3));
  vec3 clear = clearAt(world);
  float stands = a.x * a.y * a.z * b.x * b.y * b.z * uRanges * (1.0 - siteIn(clear, 0.0, 1.9)) * (1.0 - 0.9 * smoothstep(0.35, 0.9, clear.x));
  return low + max(z - low, 0.0) * stands + min(z - low, 0.0);
}
`,yj=`varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,bj=`
${_j}
uniform vec3 uSun;
varying vec2 vUv;
void main() {
  vec2 p = vUv * WORLD;
  float h = height(p, 0.4);
  // The picture holds heights in steps of 17 m. Measured over a ring, the slope does not show them.
  vec2 slope = vec2(0.0);
  for (int i = 0; i < 8; i++) {
    vec2 way = vec2(cos(0.7853982 * float(i)), sin(0.7853982 * float(i)));
    slope += way * height(p + way * 2.8, 0.7) / (4.0 * 2.8);
  }
  // Walk towards the sun. Whatever stands above the ray hides it; far ridges have a softer edge.
  vec2 way = normalize(uSun.xy);
  float climb = uSun.z / length(uSun.xy) / ${aj(13)}, lit = 1.0;
  for (int i = 1; i <= 26; i++) {
    float d = 1.5 * float(i) * (1.0 + 0.035 * float(i));
    float over = height(p + way * d, 0.4 + 0.05 * float(i)) - h - d * climb;
    lit = min(lit, 1.0 - clamp(over / (0.03 + 0.010 * d), 0.0, 1.0));
  }
  // A valley is darker than the ridges beside it. A low hill near a high range is not in a valley.
  float open = 0.5 + 1.1 * (h - height(p, 3.2)) + 0.7 * max(h - height(p, 5.0), -0.12);
  gl_FragColor = vec4(0.5 + 0.5 * clamp(slope / ${aj(.36)}, -1.0, 1.0), lit, clamp(open, 0.0, 1.0));
}`,xj=class{planes=new Float32Array(16);matrix=new xn;look({camera:{three:e}}){let t=this.matrix.multiplyMatrices(e.projectionMatrix,e.matrixWorldInverse).elements;for(let e=0;e<4;e++){let n=e>>1,r=e&1?-1:1;for(let i=0;i<4;i++)this.planes[e*4+i]=t[i*4+3]+r*t[i*4+n]}}sees({x0:e,y0:t,x1:n,y1:r,high:i}){let a=this.planes;for(let o=0;o<16;o+=4){let s=a[o],c=a[o+1],l=a[o+2];if(s*(s>0?n:e)+c*(c>0?r:t)+l*(l>0?i:-4)+a[o+3]<0)return!1}return!0}};function Sj(e,t,n,r,i){let a=new Map;for(let r of e){let[e,i]=t(r),o=Math.floor(i/n)*4096+Math.floor(e/n)+2048,s=a.get(o);s?s.push(r):a.set(o,[r])}return[...a].sort(([e],[t])=>e-t).map(([,e])=>{let n=1/0,a=1/0,o=-1/0,s=-1/0;for(let r of e){let[e,i]=t(r);n=Math.min(n,e),a=Math.min(a,i),o=Math.max(o,e),s=Math.max(s,i)}return{x0:n-r,y0:a-r,x1:o+r,y1:s+r,high:i,ids:Uint32Array.from(e)}})}var Cj=class{blocks;capacity;ids;count=0;last=NaN;kept=new Map;constructor(e,t){this.blocks=e,this.capacity=t,this.ids=new Tr(new Uint32Array(Math.max(t,1)),1),this.ids.setUsage(un)}update(e,t=0,n){let r=t|0;if(this.blocks.forEach((t,n)=>{e.sees(t)&&(r=Math.imul(r^n+1,16777619))}),r===this.last)return this.count;this.last=r;let i=this.ids.array,a=0;for(let r of this.blocks){if(!e.sees(r))continue;let o=n?this.chosen(r,t,n):r.ids;if(a+o.length>this.capacity)break;i.set(o,a),a+=o.length}return this.count=a,this.ids.clearUpdateRanges(),a&&this.ids.addUpdateRange(0,a),this.ids.needsUpdate=a>0,a}chosen(e,t,n){let r=this.kept.get(e);if(r?.rule===t)return r.ids;let i=0;for(let t of e.ids)i=n(t,wj,i);let a=wj.slice(0,i);return this.kept.set(e,{rule:t,ids:a}),a}},wj=new Uint32Array(16384),Tj={conifer:0,broadleaf:1,scrub:2,rocks:3,cactus:4},Ej={[r_.shrub]:[Tj.scrub,.5],[r_.desert]:[Tj.rocks,.26],[r_.wetland]:[Tj.scrub,.2],[r_.grass]:[Tj.scrub,.08]},eM=64,tM=24e3,nM=8,rM=5,iM=2.2,aM=1.5*Math.sqrt(3)*_i.radius**2,oM=3,sM=Math.log(1.14),cM=e=>17/e**.67,lM=e=>Math.min(aM/(.88*cM(e)**2),eM);function uM({cells:e,lie:t,sight:n}){let r=new ga,i=new ga;i.renderOrder=1.7,r.add(i);let{grid:a}=e.small,o=function(e){let t=e.grid.size,n=new Float32Array(t),r=new Uint8Array(t);for(let i=0;i<t;i++){if(!e.has[i]||e.isWater(i)||e.cover[i]===r_.foreign||e.cover[i]===r_.ice)continue;let[t,a]=e.grid.center(i),o=Math.min(Math.max((e.trees[i]-.1)*1.75,0),1)*(e.cover[i]===r_.urban?.3:1)*(.62+.5*uA(lA(t,a,58,61)));n[i]=o,r[i]=Math.round(31*Math.min(1,o+(Ej[e.cover[i]]?.[1]??0)*(1-o)))}return{wood:n,all:r}}(e.small),s=[];o.all.forEach((e,t)=>{e&&s.push(t)});let c=Sj(s,e=>a.center(e),64,14,40),l=new Cj(c,tM),u=new Cj(c,tM),d={...U,...oj(e),...t.uniforms,uSpots:{value:function(e){let t=Math.sqrt(3),n=[];for(let r=0;r<e;r++){let e=(.5+r*.7548776662)%1,i=(.5+r*.569840291)%1,a=[9,9];for(let n=-1;n<=1;n++)for(let r=-1;r<=1;r++){let o=[t*(e-n)+t/2*(i-r),1.5*(i-r)];Math.hypot(...o)<Math.hypot(...a)&&(a=o)}n.push(a)}return n}(eM).map(([e,t])=>new gt(e,t))},uClump:{value:1},uCount:{value:1},uShown:{value:1},uRound:{value:1},uPaint:{value:[cn.conifer,cn.broadleaf,cn.scrub,cn.boulder,cn.cactus].map(e=>new R(e))}},f=new ge({uniforms:d,vertexShader:mM,fragmentShader:hM}),p=new ge({uniforms:d,defines:{IS_SHADOW:1},vertexShader:mM,fragmentShader:gM,...ta}),m=(e,t,n,r,i,a)=>{let o=new ia,{point:s,index:c}=function(e,t,n){let r=[],i=[],a=t?[0,1]:[0];for(let t=0;t<e;t++){let e=r.length/3,o=e+a.length*n;a.forEach((s,c)=>{for(let l=0;l<n;l++){r.push(t,s,(l+c*.5)*2*Math.PI/n);let u=e+c*n+l,d=e+c*n+(l+1)%n;c===a.length-1?i.push(u,d,o):i.push(u,d,u+n,d,d+n,u+n)}}),r.push(t,2,0)}return{point:r,index:i}}(t,n,r);o.setAttribute(`point`,new oo(s,3)),o.setAttribute(`aId`,e.ids),o.setIndex(new tt(c,1));let l=new hn(o,i);return l.frustumCulled=!1,a.add(l),{mesh:l,g:o}},h=[m(l,nM,!1,5,f,i),m(l,nM,!1,3,p,r)],g=m(u,rM,!1,5,f,i),_=m(u,rM,!0,5,f,i),v=m(u,rM,!1,4,p,r),y=[...h,g,_,v],b=0,x=!1,S=t=>(n,r,i)=>{let s=o.all[n],c=b*s/31,l=pM(a.cols,n);for(let a=0;a<eM&&a+l<c;a++){let c=dM(e.small,o,n,a);c===Tj.conifer===t&&(x||c<Tj.scrub)&&(r[i++]=n|a<<18|c<<24|s<<27)}return i},C=S(!0),w=S(!1);return{id:`plants`,object:r,update(e){let{scale:t}=e,r=e.shown(`plants`)*_a(t,K.trees);if(d.uShown.value=r,!r){for(let{mesh:e}of y)e.visible=!1;return}let i=Math.ceil(Math.log(t)/sM),a=e.quality===`low`?.5:1;b=lM(Math.exp(i*sM))*a,x=t>iM,d.uClump.value=cM(t),d.uCount.value=lM(t)*a,d.uRound.value=Math.min(Math.max(Math.log(t/oM)/Math.log(1.3),0),1);let o=n(e),s=(i+1024)*4+Number(x)*2+Number(a===1),c=t>.7&&e.quality!==`low`,f=t>oM,p=l.update(o,s,C),m=u.update(o,s,w);h.forEach(({mesh:e,g:t},n)=>{t.instanceCount=p,e.visible=p>0&&(!n||c)});for(let{mesh:e,g:t}of[g,_,v])t.instanceCount=m,e.visible=m>0&&(e===g.mesh?!f:e===_.mesh?f:c)},dispose(){for(let{g:e}of y)e.dispose();f.dispose(),p.dispose()}}}function dM(e,{wood:t,all:n},r,i){let a=e.cover[r],o=cA(r*eM+i,51),[s]=Ej[a]??[Tj.broadleaf],[c,l]=e.grid.center(r);if(o*n[r]>t[r]*31)return s===Tj.rocks&&fM(c,l)&&cA(r*eM+i,52)<.6?Tj.cactus:s;let u=c<-650?.92:l>2250?.45:.14,d=a===r_.evergreen?.94:a===r_.mixed?.5:a===r_.deciduous?Math.min(u,.4)*.5:u;return cA(r*eM+i,53)<d?Tj.conifer:Tj.broadleaf}var fM=(e,t)=>e>-1760&&e<-1270&&t>1080&&t<1420,pM=(e,t)=>(t%e*.7548776662+.569840291*Math.floor(t/e))%1,mM=`
${sj}
${vj}
attribute vec3 point;
attribute uint aId;
uniform vec2 uSpots[${eM}];
uniform vec3 uPaint[5];
uniform float uClump, uCount, uShown, uRound;
varying vec3 vWorld, vRound;
varying float vOpen;
flat varying vec4 vTone;  // colour; light that arrives

mat2 turned(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

void main() {
  int cell_ = int(aId & 0x3ffffu), k = int(aId >> 18 & 63u), kind = int(aId >> 24 & 7u), crown = int(point.x), ring = int(point.y);
  ivec2 home = ivec2(cell_ % SMALL_SIZE.x, cell_ / SMALL_SIZE.x);
  uvec2 one = uvec2(cell_, k), seed = uvec2(cell_, k * 8 + crown + 1);
  vec4 r = vec4(random(seed, 42u), random(seed, 43u), random(seed, 44u), random(seed, 45u));

  // The clump: where it stands, and how far it has grown
  vec2 spot = turned(1.0471976 * floor(6.0 * random(uvec2(cell_, 0), 41u))) * uSpots[k];
  vec2 middle = hexCenter(home, SMALL_R) + spot * SMALL_R;
  // Clumps differ in size, and each strays a little from its spot
  float clump = uClump * (0.80 + 0.45 * random(one, 49u));
  middle += (vec2(random(one, 54u), random(one, 55u)) - 0.5) * 0.45 * uClump;
  float start = float(k) + fract(0.7548776662 * float(home.x) + 0.569840291 * float(home.y));
  float queue = uCount * float(aId >> 27) / 31.0, grown = smoothstep(start, start * 1.3 + 0.25 * min(queue, 1.0), queue) * uShown;
  if (kind > 1) grown *= smoothstep(${iM.toFixed(1)}, ${(iM*1.5).toFixed(1)}, uScale);

  // The crown: place, half widths and height, in clump widths
  bool isTree = kind < 2, isCone = kind == 0, isLast = crown == (isCone ? 7 : 4);
  float spin = 6.2831853 * random(one, 46u), around = spin + (float(crown) + 0.5 * (r.x - 0.5)) * (isCone ? ${(2*Math.PI/7).toFixed(7)} : ${(2*Math.PI/4).toFixed(7)});
  vec2 way = vec2(cos(around), sin(around)), place = vec2(0.0);
  vec3 size;
  if (isTree) {
    float w = 0.165 + 0.075 * r.z;
    if (isCone) {
      // The largest stands in the middle, the others in two rings around it.
      if (isLast) w *= 1.15; else place = ((crown & 1) == 0 ? 0.24 + 0.08 * r.y : 0.42 + 0.08 * r.y) * way;
      size = vec3(w * 0.88, w * 0.88, w * 2.6);
    } else {
      if (!isLast) place = (0.25 + 0.10 * r.y) * way;
      size = vec3(w * 1.3, w * 1.3, w * 1.65);
    }
  } else if (kind == 2) {
    if (!isLast) place = (0.30 + 0.12 * r.y) * way;
    size = vec3(vec2(0.055 + 0.04 * r.z), 0.07 + 0.03 * r.w);
  } else {
    if (crown > 0) place = (0.12 + 0.26 * r.y) * way;
    float w = crown == 0 ? 0.095 + 0.04 * r.z : 0.03 + 0.04 * r.z;
    size = vec3(w * 1.25, w, w * (0.8 + 0.5 * r.w));
    if (kind == 4 && crown < 3) size = vec3(0.032, 0.032, 0.19 + 0.09 * r.z);
  }

  // The ground under the crown: a tile, or the mountain on it
  vec2 foot = middle + place * clump;
  ivec2 big = hexAt(foot, LARGE_R), little = hexAt(foot, SMALL_R);
  uvec4 large = largeCell(big), small = uDetail > 0.0 ? smallCell(little) : uvec4(0u);
  bool isFine = uDetail > 0.5 && exists(small);
  uvec4 cell = isFine ? small : large;
  bool isHilly = reliefOf(cell) > 0;
  float wide = size.y * clump;

  // Nothing stands in water, abroad, on snow, in a river or on the ground of a site, and no tree above the tree line
  gl_Position = vec4(0.0, 0.0, 2.0, 1.0); // Behind everything: nothing is drawn.
  if (isWater(cell) || isForeign(cell)) return;
  #ifdef IS_SHADOW
    if (!isTree && uScale < 4.0) return;
  #endif
  vec3 clear = clearAt(foot);
  float real_ = realAt(foot, 0.0), aboveSnow = real_ - snowLine(foot);
  grown *= (1.0 - siteIn(clear, wide, 1.18)) * step(clear.x, 1.0 - (0.7 + wide) / 9.0) * (1.0 - smoothstep(-0.35, -0.15, aboveSnow));
  if (isTree) {
    grown *= 1.0 - smoothstep(-0.62, -0.42, aboveSnow);
    // The crests of high ranges stay open.
    if (isHilly) grown *= 1.0 - 0.8 * smoothstep(0.32, 0.60, real_ - realAt(foot, 4.0) + 0.16 * (r.w - 0.5));
  }
  if (grown <= 0.02) return;

  // Nor on a cliff
  vec4 lie = lieAt(foot);
  vec2 tilt = lie.xy * 8.0 * (1.0 + uTaller) * uRanges;
  float steep = isHilly ? length(tilt) : 0.0, ground = exists(small) ? smallTop(little, small) : topOf(large);
  grown *= 1.0 - smoothstep(1.9, 3.2, steep);
  if (grown <= 0.02) return;
  if (isHilly) ground = max(ground, sheetAt(foot, foot - hexCenter(isFine ? little : big, isFine ? SMALL_R : LARGE_R), isFine ? SMALL_R : LARGE_R, endsOf(cell), topOf(cell), isFine ? uFacets.y : uFacets.x) - 0.12);
  // On a slope a crown stands a little in the ground, or its lower side would float.
  ground -= min(0.45 * wide * steep, 0.35 * size.z * clump);

  // Its shape: a ring near the ground, a ring halfway up, and the tip
  float angle = point.z + 6.2831853 * r.w, rough = 0.84 + 0.32 * random(seed, uint(47 + int(point.z * 2.0) + ring * 13));
  vec2 dir = vec2(cos(angle), sin(angle));
  vec2 form;  // radius, height
  vec3 round_;
  if (ring == 2) { form = vec2(0.0, 1.0); round_ = vec3(0.0, 0.0, 1.0); }
  else if (ring == 0) { form = isCone ? vec2(1.0, 0.07) : kind == 4 && crown < 3 ? vec2(1.0, 0.0) : isTree ? vec2(0.94, mix(0.30, 0.16, uRound)) : vec2(1.0, 0.0); round_ = vec3(dir, isCone ? 0.35 : 0.2); }
  else {
    vec2 line = mix(vec2(0.94, 0.30), vec2(0.0, 1.0), 0.5), full = kind == 4 && crown < 3 ? vec2(0.95, 0.92) : isTree ? vec2(0.80, 0.70) : vec2(0.72, 0.72);
    form = isCone ? vec2(0.50, 0.50) : mix(line, full, isTree ? uRound : 1.0);
    round_ = vec3(dir * (isCone ? 1.0 : 0.62), isCone ? 0.45 : 0.75);
  }
  vec2 side = dir * form.x * rough * size.xy;
  vec3 world = vec3(foot + side * clump * grown, (ground + form.y * size.z * clump * grown) * uRelief);

  vRound = round_;
  // From far away crowns are small, and strong contrast would make them specks.
  float calm = smoothstep(1.6, 0.4, uScale);
  vOpen = isTree ? mix(mix(0.36, 0.6, calm), mix(1.15, 1.0, calm), form.y) : mix(0.8, 1.1, form.y);
  vec3 paint = uPaint[kind == 4 && crown > 2 ? 3 : kind];
  float vary = random(one, 48u);
  paint *= 0.80 + 0.34 * r.y + 0.22 * (vary - 0.5);
  if (kind == 1) paint *= mix(vec3(1.0), vec3(1.07, 1.0, 0.88), smoothstep(0.55, 1.0, vary));
  // A wood on the far side of a ridge is darker as a whole. So the ridge can still be read under its trees.
  float side_ = clamp(dot(normalize(vec3(-2.0 * tilt, 1.0)), uSun) / uSun.z, 0.4, 1.3);
  vTone = vec4(mix(paint, toneOf(cell), isTree ? mix(0.25, 0.45, calm) : 0.4) * mix(1.0, side_, 0.75), mix(0.25, 1.0, lie.z));
  #ifdef IS_SHADOW
    world = shadowAt(world, (ground + 0.03) * uRelief);
  #endif
  vWorld = world;
  gl_Position = projectionMatrix * viewMatrix * vec4(world, 1.0);
}`,hM=`
${sj}
varying vec3 vWorld, vRound;
varying float vOpen;
flat varying vec4 vTone;
void main() {
  vec3 facet = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
  vec3 color = shade(vTone.rgb, normalize(mix(normalize(vRound), facet, 0.4)), vOpen, vTone.a);
  gl_FragColor = vec4(fadeOut(haze(color, vWorld.xy), vWorld.xy), 1.0);
  #include <colorspace_fragment>
}`,gM=`
${sj}
uniform float uShown;
void main() { gl_FragColor = vec4(0.004, 0.007, 0.012, ${r} * uShown * uRelief); }`,_M=({patterns:e,depth:t})=>({uPatterns:{value:e},uDepth:{value:t},uDeep:{value:new R(Eo.deep)},uShelf:{value:new R(Eo.shelf)},uShallow:{value:new R(Eo.shallow)},uFoam:{value:new R(Eo.foam)},uLake:{value:new R(Eo.lake)}}),vM=`
${gA}
uniform sampler2D uDepth;
uniform vec3 uDeep, uShelf, uShallow, uFoam, uLake;

/** Depth of the water, 0 to 1, and how close land is, 0 to 1. */
vec2 floorAt(vec2 world) { return texture(uDepth, (world - ORIGIN) / (ORIGIN_FAR - ORIGIN)).rg; }

/** Distance in km from a point in a water hexagon to the nearest land hexagon beside it. \`at\` starts at the middle. */
float shoreAt(vec2 at, uint shore, float radius) {
  if (shore == 0u) return 1e3;
  vec3 out_ = vec3(dot(at, D0), dot(at, D1), dot(at, D2)), apothem = vec3(radius * 0.8660254);
  vec3 past = max(abs(vec3(at.y, dot(at, vec2(-D1.y, D1.x)), dot(at, vec2(-D2.y, D2.x)))) - radius * 0.5, 0.0);
  vec3 a = mix(vec3(1e3), sqrt((apothem - out_) * (apothem - out_) + past * past), flagsOf(shore));
  vec3 b = mix(vec3(1e3), sqrt((apothem + out_) * (apothem + out_) + past * past), flagsOf(shore >> 3));
  a = min(a, b);
  return min(a.x, min(a.y, a.z));
}

/** Distance in km to the edge of the hexagon that holds the point. */
float edgeAt(vec2 at, float radius) {
  vec3 p = abs(vec3(dot(at, D0), dot(at, D1), dot(at, D2)));
  return radius * 0.8660254 - max(p.x, max(p.y, p.z));
}

/** A line \`wide\` km across that never gets thinner than a pixel, only fainter. \`px\` is km per pixel. */
float fineLine(float distance_, float wide, float px) {
  float least = 1.1 * px, w = max(wide, least);
  return (1.0 - smoothstep(0.5 * w - 0.5 * px, 0.5 * w + 0.5 * px, abs(distance_))) * min(1.0, 0.35 + 0.65 * wide / w);
}

/** Slope and tone of the surface. Waves keep their size on the screen, so the sea looks the same at every scale. */
vec3 waves(vec2 world) {
  float e = log2(420.0 / uScale), whole = floor(e), far = smoothstep(0.25, 0.75, e - whole), size = exp2(whole);
  vec2 drift = uTime * vec2(0.006, 0.0035);
  vec3 a = texture(uPatterns, vec3(world / size + drift, ${fA.water})).rgb;
  vec3 b = texture(uPatterns, vec3(world / (2.0 * size) + drift * 0.5, ${fA.water})).rgb;
  return mix(a, b, far) * 2.0 - 1.0;
}

/**
 * Water next to land: a pale shallow rim, a fine line of foam on the shore and a broken one a little way out.
 * \`shore\` is the distance to the shore in km, \`size\` the radius of the hexagons there.
 */
vec3 rim(vec3 color, vec2 world, float shore, float size, float px, float strength) {
  if (shore > size) return color;
  float breath = sin(uTime * 0.32 + 0.11 * (world.x + world.y) / size * 3.0);
  color = mix(color, uShallow, strength * (1.0 - shore / size) * (0.55 * exp(-shore / (0.16 * size)) + 0.26 * exp(-shore / (0.55 * size))));
  // Close up, foam stays a line of two pixels. Any wider, it would be an outline.
  float line = fineLine(shore, min(0.05 * size, 1.9 * px), px) * 0.46;
  float broken = texture(uPatterns, vec3(world / (5.0 * size), ${fA.grass})).r;
  float second = fineLine(shore - size * (0.165 + 0.018 * breath), min(0.022 * size, 1.3 * px), px) * smoothstep(0.48, 0.62, broken) * 0.24;
  second *= smoothstep(0.05, 0.02, px / size);
  return mix(color, uFoam, strength * max(line, second));
}
`,yM=1<<24,bM=0xffffff;function xM(e){let{cells:t,lie:n,sight:r}=e,i=new ga,a=new ga;a.renderOrder=1.5,i.add(a);let o={...U,...oj(t),..._M(e),...n.uniforms,uSlate:{value:new R(de.slate)},uSandstone:{value:new R(de.sandstone)},uSnow:{value:new R(de.snow)}},s=[t.large,t.small].map((e,n)=>{let{grid:r}=e,i=[];for(let a=0;a<r.size;a++)e.has[a]&&e.isRugged(a)&&i.push(n===0&&t.covered[a]?a|yM:a);let s=new Cj(Sj(i,e=>r.center(e&bM),n?64:200,r.radius,46),i.length),c={uSplit:{value:1},uSide:{value:1}},l=new ge({uniforms:{...o,...c},defines:{LEVEL:n},extensions:{clipCullDistance:!0,multiDraw:!1},vertexShader:CM,fragmentShader:wM});return{grid:r,list:s,own:c,material:l,meshes:uj.map(e=>{let{corner:t,toward:n,index:r}=function(e){let t=[],n=[],r=[],i=new Map,a=(t,n)=>[t*Math.sqrt(3)/2/e,(t/2+n)/e];for(let r=-e;r<=e;r++)for(let o=-e;o<=e;o++)Math.abs(r+o)>e||(i.set(`${r},${o}`,t.length/2),t.push(...a(r,o)),n.push(...r&1?o&1?a(1,-1):a(1,0):o&1?a(0,1):[0,0]));for(let t=-e;t<e;t++)for(let n=-e;n<=e;n++)for(let e of[[[t,n],[t+1,n],[t,n+1]],[[t+1,n],[t+1,n+1],[t,n+1]]]){let t=e.map(([e,t])=>i.get(`${e},${t}`));t.every(e=>e!==void 0)&&r.push(...t)}return{corner:t,toward:n,index:r}}(e),i=new ia;i.setAttribute(`corner`,new oo(t,2)),i.setAttribute(`toward`,new oo(n,2)),i.setAttribute(`aId`,s.ids),i.setIndex(new tt(r,1));let o=new hn(i,l);return o.frustumCulled=!1,a.add(o),{n:e,mesh:o,g:i}})}}),c=(e,t,n)=>(e&yM||(t[n++]=e),n);return{id:`relief`,object:i,update(e){let{scale:t,detail:n}=e,i=r(e);s.forEach(({grid:e,list:r,own:a,meshes:o},s)=>{let l=s?n>0?r.update(i):0:n<1?r.update(i):r.update(i,1,c),{n:u,split:d}=fj(s?t:Math.min(t,4),e.radius);a.uSplit.value=d,a.uSide.value=e.radius/u;for(let e of o)e.mesh.visible=e.n===u&&l>0,e.g.instanceCount=l})},dispose(){for(let{material:e,meshes:t}of s){e.dispose();for(let{g:e}of t)e.dispose()}}}}var SM=`
#if LEVEL == 1
  #define RADIUS SMALL_R
  #define SIZE SMALL_SIZE
  #define TABLE uSmall
  #define SIDE uFacets.y
#else
  #define RADIUS LARGE_R
  #define SIZE LARGE_SIZE
  #define TABLE uLarge
  #define SIDE uFacets.x
#endif
`,CM=`
${sj}
${vj}
${SM}
attribute vec2 corner;  // on a hexagon of radius 1
attribute vec2 toward;
attribute uint aId;
uniform float uSplit, uSide;
varying vec3 vWorld;
varying float vAbove;   // km above the flat top of the tile
varying float vAround;  // real height in km of the country around
varying float vReal;    // real height in km here
varying vec4 vLie;
#ifdef GL_ANGLE_clip_cull_distance
  out highp float gl_CullDistance[1];
#endif

/** Where a corner of the net stands. \`loose\` is how far it may stray from the lattice, in km. */
vec3 place(vec2 corner_, vec2 middle, uint ends, float ground, float loose) {
  vec2 at = corner_ * RADIUS, world = middle + at;
  uvec2 lattice = uvec2((world - ORIGIN) / (RADIUS * vec2(0.8660254, 0.5) / 16.0) + 64.5);
  world += loose * (vec2(random(lattice, 31u), random(lattice, 32u)) - 0.5);
  return vec3(world, sheetAt(world, at, RADIUS, ends, ground, SIDE));
}

void main() {
  int c = int(aId & ${bM}u);
  ivec2 hex = ivec2(c % SIZE.x, c / SIZE.x);
  uvec4 cell = texelFetch(TABLE, hex, 0);
  uint ends = endsOf(cell);
  vec2 middle = hexCenter(hex, RADIUS);
  float ground = topOf(cell), loose = 0.55 * uSide, wide = loose * (2.0 - uSplit);
  // A corner that is new in this net starts halfway between its two neighbours in the net before. This is one loop because the
  // compiler takes far longer over three copies of the same work.
  bool isShared = toward == vec2(0.0), isMoving = !isShared && uSplit < 1.0;
  vec3 world = vec3(0.0);
  for (int i = 0; i < (isMoving ? 3 : 1); i++) {
    vec3 at = place(corner + float(i == 0 ? 0 : 3 - 2 * i) * toward, middle, ends, ground, i > 0 || isShared ? wide : loose);
    world += at * (isMoving ? (i == 0 ? uSplit : 0.5 - 0.5 * uSplit) : 1.0);
  }
  vAbove = world.z - ground;
  vAround = realAt(world.xy, 4.6);
  vReal = realAt(world.xy, max(log2(uSide / 2.0), 0.0));
  vLie = lieAt(world.xy);
  #ifdef GL_ANGLE_clip_cull_distance
    // The chip drops a facet when all three corners lie under the flat top of the tile. In many ranges that is every third one.
    gl_CullDistance[0] = uDetail > 0.0 && uDetail < 1.0 ? 1.0 : vAbove + 0.2;
  #endif
  // Both sizes of hexagon draw the same mountains. While they change places, the new sheet grows under the old one, they
  // change over halfway, and the old one sinks away. So nothing pops where only one of them has a mountain.
  #if LEVEL == 1
    world.z = mix(SEA_Z - 1.0, world.z, smoothstep(0.0, 0.5, uDetail)) - 2.5 * (1.0 - uDetail);
  #else
    if ((aId & ${yM}u) != 0u) world.z = mix(world.z, SEA_Z - 1.0, smoothstep(0.5, 1.0, uDetail)) - 2.5 * uDetail;
  #endif
  world.z *= uRelief;
  vWorld = world;
  gl_Position = projectionMatrix * viewMatrix * vec4(world, 1.0);
}`,wM=`
${sj}
${vj}
${vM}
${SM}
uniform vec3 uSlate, uSandstone, uSnow;
varying vec3 vWorld;
varying float vAbove, vAround, vReal;
varying vec4 vLie;

void main() {
  vec2 p = vWorld.xy;
  float px = 1.0 / uScale, near = closeUp(), radius = LARGE_R;
  ivec2 hex = hexAt(p, LARGE_R);
  uvec4 cell = uvec4(0u);
  #if LEVEL == 1
    ivec2 small = hexAt(p, SMALL_R);
    cell = smallCell(small);
    if (exists(cell)) { hex = small; radius = SMALL_R; }
  #endif
  if (radius == LARGE_R) cell = largeCell(hex);
  vec2 at = p - hexCenter(hex, radius);

  // Facets give the crisp planes. The real slope adds what is too small for a facet, most of all from far away. Close up, facets
  // are as fine as the pictures of light and height, so what their corners know is enough.
  vec3 facet = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
  facet *= sign(facet.z);
  vec4 lie = vLie;
  float real = vReal;
  if (near < 1.0) {
    lie = mix(lieOf(textureLod(uLie, (p - ORIGIN) / WORLD, max(log2(px / 3.03), 0.0))), lie, near);
    real = mix(realAt(p, max(log2(px), 0.0)), real, near);
  }
  int cover = coverOf(cell);
  bool isAbroad = isForeign(cell);
  float woods = smoothstep(0.10, 0.45, treesOf(cell));
  // Under trees all slopes are green, so their light has to tell more.
  vec3 soft = normalize(vec3(-lie.xy * 8.0 * (1.0 + uTaller) * mix(1.0, 2.2, woods) * uRelief, 1.0));
  vec3 normal = normalize(mix(facet, soft, mix(0.42, 0.16, smoothstep(0.35, 1.3, uScale))));

  // The patterns lie on the slopes at the size they have on the tiles: rock, and whatever grows on the tile itself.
  float rise = real - vAround, snow = snowLine(p);
  vec4 stone = vec4(0.5);
  if (woods < 1.0 || real > snow - 0.9) stone = pattern((p + vWorld.z * vec2(0.35, 0.6)) / (1.8 * RADIUS), ${fA.rock}, 1.8 * RADIUS, px);
  vec4 skin = pattern(p / (2.0 * RADIUS), woods > 0.5 ? ${fA.canopy} : COVER_PATTERN[cover], 2.0 * RADIUS, cover == 6 ? 2.0 * px : px);
  float grain = stone.r - 0.5;
  float dry = cover == 7 ? 1.0 : cover == 6 ? 0.6 : cover == 5 ? 0.3 : 0.05;

  vec3 low = toneOf(cell) * (0.57 + 0.9 * skin.r) * (1.0 + 0.3 * grain);
  // Broken faces, and thin beds of stone where a slope is steep. Beds fade out before they get finer than two pixels.
  float beds = sin(vWorld.z * 5.2 + 5.0 * grain) * smoothstep(0.5, 0.16, px) * smoothstep(0.86, 0.6, facet.z);
  vec3 rock = mix(uSlate, uSandstone, dry) * (1.0 + 0.95 * grain + 0.09 * beds);
  if (isAbroad) rock *= 0.42;
  // All edges between snow, rock and green are about two pixels wide, as on a painted model.
  float blur = clamp(0.12 * px, 0.015, 0.17);
  // Rock shows on crests and steep sides. Under the tree line a wooded mountain stays green almost to the top.
  float above = smoothstep(-blur, blur, real - snow + 0.41 + 0.55 * grain);
  // Hills have soil to the top.
  float crest = smoothstep(-blur, blur, rise - 0.23 + 0.7 * grain) * (reliefOf(cell) > 1 ? 1.0 : 0.2), steep = smoothstep(0.74, 0.42, normal.z);
  float bare = clamp(crest * mix(0.85, 0.06, woods) + steep * mix(0.4, 0.12, woods) + above, 0.0, 1.0);
  low *= (1.0 + 0.10 * crest * woods) * floorLight(treesOf(cell));
  float white = smoothstep(-blur, blur, real - snow - 0.13 + 0.55 * grain + 0.35 * (normal.z - 0.7)) * (isAbroad ? 0.22 : 1.0);
  vec3 tone = mix(mix(low, rock, bare), uSnow, white);

  vec2 rough = mix((skin.gb * 2.0 - 1.0) * 0.75, (stone.gb * 2.0 - 1.0) * 0.45, bare) * (1.0 - 0.7 * white);
  normal = normalize(vec3(normal.xy + rough, normal.z));
  // A steep side is dark where it meets the ground. A gentle one is not, or a low hill would look like a stain.
  float open = mix(0.58, 1.12, lie.w) * mix(mix(1.0, 0.6, smoothstep(0.02, 0.22, 1.0 - facet.z)), 1.0, smoothstep(0.0, 1.3, vAbove));
  vec3 color = shade(tone, normal, open, mix(0.2, 1.0, lie.z));
  // The joint between tiles runs on over a mountain, but there it is only a hint.
  color *= 1.0 - mix(0.5, 0.2, smoothstep(0.5, 4.0, vAbove)) * fineLine(edgeAt(at, radius), 0.026 * radius, px);
  gl_FragColor = vec4(fadeOut(haze(color, p), p), 1.0);
  #include <colorspace_fragment>
}`,TM=[`basins`,`ports`,`terminals`,`rail`,`biofuels`],EM=.3,eN=.06,tN=250,nN=2.5;function rN({engine:e,inputs:t},n){let r,i=[],a=``,o=()=>{let{scale:n}=e.camera.view,i=ao(n)/aa(n),a=r;return a?a.things.map((e,t)=>{let{x:r,y:o,size:s}=a.at(t,n);return{at:[r,o],size:s*i}}).filter(({size:e})=>e>.02):(t.get(`refineries`)?.refineries??[]).map(({lon:e,lat:t,capacity_bcd:n})=>({at:q(e,t),size:fo(n/1e3)}))},s=()=>n.draw({sites:[...o(),...i]}),c=function(e,t){let n=1,r=``,i=-1/0;return a=>{if(a.mix.hex<=0)return;let o=TM.flatMap(t=>a.shown(t)>0?e.get(t)??[]:[]),s=o.map(e=>`${e.id} ${e.moves}`).join();if(s===r&&Math.abs(Math.log(a.scale/n))<(a.moving?EM:eN))return;let c=performance.now();if(c-i<tN){e.invalidate();return}i=c,r=s,n=a.scale;let l=ao(n)/aa(n);t(o.flatMap(e=>e.clears?.(n)??[]).map(({at:e,size:t})=>({at:e,size:t*l})))}}(e,t=>{let n=2*nN/aa(e.camera.view.scale);i=t.map(({at:e,size:t})=>({at:e,size:Math.max(t,n)})),s()}),l=[t.on(`refineries`,s),t.on(`gauges`,e=>{let t=e?.gauges.map(e=>e.id)??[];t.length&&t.join()!==a&&(a=t.join(),n.draw({groups:t.flatMap(e=>E0[e]??[]).map(({at:e})=>e)}))})];return{update(t){let n=e.get(`refineries`)?.stands;n!==r&&(r=n,s()),c(t)},stop(){for(let e of l)e()}}}var iN=[[`cell`,`u32`],[`elev`,`i16`],[`rough`,`i16`],[`cover`,`u8`],[`relief`,`u8`],[`region`,`u8`],[`state`,`u8`],[`forest`,`u8`],[`urban`,`u8`],[`coast`,`u8`]],aN=2,oN=4,sN=8;function cN(e){let t=G.x1-G.x0,n=G.y1-G.y0,r=new Tt(t*3,n*3),i=new ge({uniforms:{...U,...oj(e.cells),..._M(e)},vertexShader:`
      ${sj}
      varying vec2 vWorld;
      void main() {
        vWorld = position.xy + ORIGIN + vec2(${t/2}.0, ${n/2}.0);
        gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, SEA_Z * uRelief - 0.02, 1.0);
      }`,fragmentShader:`
      ${sj}
      ${vM}
      varying vec2 vWorld;

      /** Rim, foam and joints for one size of hexagon. The rim is as wide as suits a hexagon of radius rim_. \`shore\` marks its edges with land beside them. */
      vec3 beside(vec3 color, ivec2 c, uint shore, float radius, float rim_, float near, float px) {
        vec2 at = vWorld - hexCenter(c, radius);
        float edge = edgeAt(at, radius);
        color *= 1.0 + uRelief * near * (0.10 * (random(uvec2(c), 5u) - 0.5) - 0.34 * fineLine(edge, 0.02 * radius, px));
        return rim(color, vWorld, shoreAt(at, shore, radius), rim_, px, uRelief);
      }

      void main() {
        vec2 look = floorAt(vWorld);
        float px = length(vec2(length(dFdx(vWorld)), length(dFdy(vWorld)))) * 0.72, near = smoothstep(0.02, 0.5, look.g);
        vec3 wave = waves(vWorld);
        // Banks far out at sea would only look like smudges, so the floor counts less the farther land is.
        float deep = mix(look.r, 1.0, 0.7 * (1.0 - near));
        vec3 color = mix(mix(uShallow, uShelf, smoothstep(0.0, 0.42, deep)), uDeep, smoothstep(0.38, 0.95, deep));
        color *= 1.0 + 0.16 * wave.x;
        vec3 normal = normalize(vec3(wave.yz * 0.5, 1.0));

        ivec2 l = hexAt(vWorld, LARGE_R), s = hexAt(vWorld, SMALL_R);
        uvec4 small = uDetail > 0.0 ? smallCell(s) : uvec4(0u);
        // Out at sea there are no small hexagons. There the large ones stay, but only along land that stays large too.
        bool isNear = exists(small);
        float fine = smoothstep(0.0, 1.0, uDetail);
        uvec4 large = largeCell(l);
        vec3 large_ = fine < 1.0 ? beside(color, l, shoreOf(large), LARGE_R, LARGE_R, near, px) : color;
        vec3 small_ = fine > 0.0 ? beside(color, isNear ? s : l, isNear ? shoreOf(small) : largeShoreOf(large), isNear ? SMALL_R : LARGE_R, SMALL_R, near, px) : color;
        color = shade(mix(large_, small_, fine), normal, 1.0);
        // A hint of the bright evening sky, low in the north-west.
        color += uSkyColor * 0.012 * smoothstep(0.1, 1.0, dot(normalize(vWorld - uFocus + 1e-3), normalize(uSun.xy))) * length(vWorld - uFocus) / uReach;
        color = haze(color, vWorld);
        // In the west the sea runs on. Towards the other edges all of it fades with the land that ends there: beyond them the
        // depth picture only repeats its last row, and the sea would show it as stripes.
        float inside = min(ORIGIN_FAR.x - vWorld.x + 120.0, min(ORIGIN_FAR.y - vWorld.y, vWorld.y - ORIGIN.y));
        color = mix(color, fadeOut(color, vWorld), max(smoothstep(0.0, 0.3, look.g), 1.0 - smoothstep(60.0, 520.0, inside)));
        // Eight bits are too few for such dark, smooth tones. A little fixed noise hides the steps.
        gl_FragColor = vec4(color, 1.0);
        #include <colorspace_fragment>
        gl_FragColor.rgb += (hash2(gl_FragCoord.xy) - 0.5) / 255.0;
      }`}),a=new hn(r,i),o=new ga,s=new ga;return a.frustumCulled=!1,s.renderOrder=5.5,s.add(a),o.add(s),{id:`sea`,object:o,update(){},dispose(){r.dispose(),i.dispose()}}}var lN=e=>Math.min(1,Math.log2(1+Math.max(e,0)/12)/8.4);function uN({large:e,small:t}){let n=Math.ceil((G.x1-G.x0)/sN),r=Math.ceil((G.y1-G.y0)/sN),i=new Float32Array(n*r),a=new Float32Array(n*r),o=(e,t,o)=>{let{grid:s}=e,c=Math.ceil(t/sN);for(let l=0;l<s.size;l++){if(!e.has[l]||e.cover[l]===3)continue;let u=e.isWater(l);if(!u&&!e.isShore(l))continue;let[d,f]=s.center(l),p=(d-G.x0)/sN-.5,m=(f-G.y0)/sN-.5,h=u?lN(-e.elev[l]):0,g=o*(u?1:.25),[_,v]=[Math.max(0,Math.round(p)-c),Math.min(n-1,Math.round(p)+c)];for(let e=Math.max(0,Math.round(m)-c);e<=Math.min(r-1,Math.round(m)+c);e++)for(let r=_;r<=v;r++){let o=((r-p)**2+(e-m)**2)*sN*sN/(t*t);if(o>=1)continue;let s=g*(1-o)**2;i[e*n+r]+=s*h,a[e*n+r]+=s}}};o(e,58,1),o(t,21,3);let s=new Float32Array(n*r);for(let t=0;t<r;t++)for(let r=0;r<n;r++){if(r%3||t%3){s[t*n+r]=s[(t-t%3)*n+r-r%3];continue}let i=e.grid.cellAt(G.x0+(r+1.5)*sN,G.y0+(t+1.5)*sN);s[t*n+r]=+(i>=0&&!e.isWater(i))}let c=dN(dN(s,n,r,9),n,r,9),l=new Uint8Array(n*r*2);for(let e=0;e<n*r;e++)l[e*2]=Math.round(255*(a[e]?i[e]/a[e]:1)),l[e*2+1]=Math.round(255*Math.min(1,c[e]));let u=new wa(l,n,r,gr,no);return u.minFilter=u.magFilter=ca,u.wrapS=u.wrapT=as,u.unpackAlignment=1,u.needsUpdate=!0,u}function dN(e,t,n,r){let i=(e,t,n,i,a)=>{let o=new Float32Array(e.length);for(let s=0;s<n;s++){let n=0;for(let o=-r;o<=r;o++)n+=e[s*a+Math.min(Math.max(o,0),t-1)*i];for(let c=0;c<t;c++)o[s*a+c*i]=n/(2*r+1),n+=e[s*a+Math.min(c+r+1,t-1)*i]-e[s*a+Math.max(c-r,0)*i]}return o};return i(i(e,t,n,1,t),n,t,t,1)}var fN={color:`#23282d`,height:3},pN={color:`#171b1f`,height:.4},mN=16,hN=.12;function gN(e){let{engine:t,world:n,cells:r,lie:i,sight:a}=e,o=new ga,s=new Float32Array(64),c=new Float32Array(64),l=[0,0,0,0],u=[0,0],d={...U,...oj(r),..._M(e),...i.uniforms,uSlate:{value:new R(de.slate)},uLamp:{value:new R(tr.lamp)},uPlate:{value:s},uPlates:{value:0},uMark:{value:l},uShown:{value:1}},f=[r.large,r.small].map((e,t)=>{let{grid:n}=e,r=function(){let e=[],t=[],n=[];for(let n=0;n<6;n++)e.push(n,1),t.push(-1);n.push(0,1,2,0,2,3,0,3,4,0,4,5);for(let r=0;r<3;r++){let i=t.length;e.push(0,1,0,0,1,0,1,1),t.push(r,r,r,r),n.push(i,i+1,i+2,i,i+2,i+3)}let r=new ia;return r.setAttribute(`corner`,new oo(e,2)),r.setAttribute(`side`,new oo(t,1)),r.setIndex(new tt(n,1)),r}(),i=[];for(let t=0;t<n.size;t++)e.has[t]&&(!e.isWater(t)||e.cover[t]===3)&&i.push(t);let a=new Cj(Sj(i,e=>n.center(e),t?64:200,n.radius,32),i.length);r.setAttribute(`aId`,a.ids);let s=new ge({uniforms:d,defines:{LEVEL:t},vertexShader:vN,fragmentShader:yN}),c=new hn(r,s);return c.frustumCulled=!1,o.add(c),{level:e,list:a,geometry:r,material:s,mesh:c}}),p=(e,t,n)=>(r.covered[e]||(t[n++]=e),n),m=n.manifest.regions,h=new R,g=e=>{for(let t=0;t<mN;t++){let{color:n,height:r}=t===0?pN:e.get(m[t]??``)??fN;h.set(n),c.set([h.r,h.g,h.b,r],t*4)}t.invalidate()};g(new Map),s.set(c);let _=e=>{let t=1-Math.exp(-e/hN),n=!1,r=(e,r)=>e===r||Math.abs(r-e)<.001?r:(n=!0,e+(r-e)*t);for(let e=0;e<s.length;e++)s[e]=r(s[e],c[e]);for(let e of[0,1])l[e*2+1]=r(l[e*2+1],u[e]);return n},v=(e,t,r)=>{let i=r.mix.fundamentals/Math.max(r.mix.hex+r.mix.fundamentals,1e-6),{z0:a,z1:o}=n.ground(e,t),c=a+(o-a)*r.detail,l=U.uRelief.value;if(!i)return c*l;let u=n.regionAt(e,t),d=s[Math.max(m.indexOf(u??``),0)*4+3];return(c+((c<=-1&&!u?c:d)-c)*i)*l};return{id:`tiles`,object:o,update(e){let{hex:n,fundamentals:r}=e.mix,i=a(e);d.uPlates.value=r/Math.max(n+r,1e-6),d.uShown.value=e.shown(`tiles`);let[o,s]=f;o.geometry.instanceCount=e.detail>0?o.list.update(i,1,p):o.list.update(i,0),s.mesh.visible=e.detail>0,s.mesh.visible&&(s.geometry.instanceCount=s.list.update(i)),_(e.animate||e.mode===`fundamentals`?e.dt||.016:10)&&t.invalidate()},setPlates:g,mark(e,n){[e,n].forEach((e,t)=>{let n=e?m.indexOf(e):-1;u[t]=+(n>0),n>0&&(l[t*2]=n)}),t.invalidate()},heightAt:v,pick(e,t,r){if(r.mix.fundamentals<=.5)return null;let i=r.camera.groundZ,a=r.camera.groundAt(e,t,i);for(let n=0;n<6&&a;n++){let n=v(a[0],a[1],r);if(Math.abs(n-i)<.05)break;i+=(n-i)*.7,a=r.camera.groundAt(e,t,i)}let o=a?n.regionAt(a[0],a[1]):null;return a&&o?{kind:`region`,layer:`tiles`,id:o,x:a[0],y:a[1],distance:1e6}:null},dispose(){for(let{geometry:e,material:t}of f)e.dispose(),t.dispose()}}}var _N=`
uniform vec4 uPlate[${mN}];
uniform float uPlates, uShown;
uniform float uMark[4];

/** Turn and shift of the pattern on one tile, so no two tiles look the same. Fields and streets keep to four directions. */
vec4 turnOf(uvec2 c, uvec4 cell) {
  float a = random(c, 11u), b = random(c, 12u);
  int cover = coverOf(cell);
  bool square = cover == 4 || cover == 12;
  float angle = square ? 1.5707963 * floor(a * 4.0) + 0.34 * (b - 0.5) : cover == 7 ? 0.5 + 0.7 * (a - 0.5) + 3.1415927 * step(0.8, b) : 6.2831853 * a;
  return vec4(cos(angle), sin(angle), random(c, 13u), random(c, 14u));
}`,vN=`
${sj}
${_N}
attribute vec2 corner;  // x: corner of the top face, or 0 and 1 for the ends of a wall. y: 1 at the top, 0 at the foot
attribute float side;   // -1 on the top face, else 0 to 2 for the walls
attribute uint aId;
flat varying uvec4 vCell;
flat varying ivec2 vHex;
flat varying vec4 vTurn;
flat varying vec3 vRiseA, vRiseB;
flat varying float vSide;  // -1 on the top face, else the neighbour that the wall faces
varying vec2 vAt;
varying vec3 vWorld;
varying vec2 vWall;  // km below the top and above the foot
const vec2 CORNER[6] = vec2[6](${[0,1,2,3,4,5].map(e=>`vec2(${yi(e).map(e=>e.toFixed(7)).join(`, `)})`).join(`, `)});

#if LEVEL == 1
  #define RADIUS SMALL_R
  #define SIZE SMALL_SIZE
  #define TABLE uSmall
#else
  #define RADIUS LARGE_R
  #define SIZE LARGE_SIZE
  #define TABLE uLarge
#endif

/** Height of a tile now, while hexagons change size and while regions rise. */
float heightOf(ivec2 c, uvec4 cell) {
  #if LEVEL == 1
    float top = smallTop(c, cell);
  #else
    float top = topOf(cell);
  #endif
  if (uPlates > 0.0 && !isWater(cell)) top = mix(top, uPlate[regionOf(cell)].w, uPlates);
  return top * uRelief;
}

void main() {
  vHex = ivec2(int(aId) % SIZE.x, int(aId) / SIZE.x);
  vCell = texelFetch(TABLE, vHex, 0);
  vec2 middle = hexCenter(vHex, RADIUS), towards = cameraPosition.xy - middle + 1e-3;
  int number = int(corner.x), wall = -1;
  if (side >= 0.0) {
    // Of the six sides only three can face the reader: the one closest to his direction, and one on each side of it.
    wall = (int(floor(atan(towards.y, towards.x) / 1.0471976 + 0.5)) + 5 + int(side)) % 6;
    number = (wall + number) % 6;
  }
  vSide = float(wall);
  vTurn = turnOf(uvec2(vHex), vCell);
  vRiseA = risesOf(vCell.z) * uRelief;
  vRiseB = risesOf(vCell.z >> 12) * uRelief;
  float top = heightOf(vHex, vCell), foot = top;
  if (wall >= 0) {
    ivec2 n = hexNext(vHex, wall);
    uvec4 other = inGrid(n, SIZE) ? texelFetch(TABLE, n, 0) : uvec4(0u);
    foot = exists(other) ? min(top, heightOf(n, other)) : (SEA_Z - 1.0) * uRelief;
  } else if (uPlates > 0.0) {
    // Regions rise together, so only their outer edges throw shade.
    vec3 a = vec3(0.0), b = vec3(0.0);
    for (int k = 0; k < 6; k++) {
      ivec2 n = hexNext(vHex, k);
      uvec4 other = inGrid(n, SIZE) ? texelFetch(TABLE, n, 0) : uvec4(0u);
      float rise = exists(other) ? max(heightOf(n, other) - top, 0.0) : 0.0;
      if (k < 3) a[k] = rise; else b[k - 3] = rise;
    }
    vRiseA = a; vRiseB = b;
  }
  float z = corner.y > 0.5 ? top : foot;
  vWall = vec2(top - z, z - foot);
  vAt = CORNER[number] * RADIUS;
  vWorld = vec3(middle + vAt, z);
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`,yN=`
${sj}
${vM}
${vj}
${_N}
uniform vec3 uSlate, uLamp;
flat varying uvec4 vCell;
flat varying ivec2 vHex;
flat varying vec4 vTurn;
flat varying vec3 vRiseA, vRiseB;
flat varying float vSide;
varying vec2 vAt;
varying vec3 vWorld;
varying vec2 vWall;

#if LEVEL == 1
  #define RADIUS SMALL_R
#else
  #define RADIUS LARGE_R
#endif

// By cover, in the order of \`COVER\`: strength of the tone of its pattern, and of its relief.
const float TONE[15] = float[15](0.2, 0.0, 0.0, 0.0, 0.62, 0.58, 0.55, 0.5, 0.62, 0.62, 0.62, 0.6, 0.55, 0.3, 0.3);
const float BUMP[15] = float[15](0.4, 0.0, 0.0, 0.0, 0.75, 0.8, 0.95, 0.9, 0.95, 0.95, 0.95, 0.8, 0.8, 0.8, 0.5);

/** Colour of a lake. */
vec3 lake(uvec4 cell, vec2 at, float radius, float px) {
  vec3 wave = waves(vWorld.xy);
  // The middle of a large lake is as dark as the sea.
  vec3 tone = rim(mix(mix(uDeep, uShelf, 0.6), uLake, smoothstep(0.25, 0.85, floorAt(vWorld.xy).y)) * (1.0 + 0.16 * wave.x), vWorld.xy, shoreAt(at, shoreOf(cell), radius), radius, px, 0.55 * uRelief);
  tone *= 1.0 - 0.3 * fineLine(edgeAt(at, radius), 0.02 * radius, px);
  return shade(tone, normalize(vec3(wave.yz * 0.5, 1.0)), 1.0);
}

/** Colour of a top face in the evening light. \`at\` is the place on the tile in km from its middle, \`range\` the sun that mountains leave. */
vec3 ground(uvec2 id, uvec4 cell, vec4 turn, vec3 riseA, vec3 riseB, vec2 at, float radius, float px, float range) {
  int cover = coverOf(cell);
  vec3 tone = toneOf(cell), glow = vec3(0.0), normal = vec3(0.0, 0.0, 1.0);
  float edge = edgeAt(at, radius);

  // Surface
  float plain = 1.0 - uPlates;
  vec2 uv = mat2(turn.x, turn.y, -turn.y, turn.x) * at / (2.0 * radius) + turn.zw;
  // Bushes would be specks before they blend, so they blend earlier.
  vec4 look = pattern(uv, COVER_PATTERN[cover], 2.0 * radius, cover == 6 ? 2.0 * px : px);
  float value = (look.r * 2.0 - 1.0) * TONE[cover] * plain;
  tone *= value > 0.0 ? 1.0 + 0.9 * value : 1.0 / (1.0 - 1.1 * value);
  tone *= mix(1.0, floorLight(treesOf(cell)), plain);
  normal.xy = mat2(turn.x, -turn.y, turn.y, turn.x) * (look.gb * 2.0 - 1.0) * BUMP[cover] * plain;
  if (cover == 11) {
    tone = mix(tone, uLake * 0.8, look.a * 0.85 * plain);
    normal.xy *= 1.0 - look.a;
  } else if (cover == 12) {
    // From far away single lamps melt together. They then count more, so a town keeps its glow.
    glow = uLamp * look.a * (0.35 + 1.5 * townOf(cell)) * mix(3.6, 1.15, smoothstep(1.5, 9.0, uScale)) * plain;
  }
  tone = mix(tone, uPlate[regionOf(cell)].rgb * (0.985 + 0.03 * random(id, 21u)), uPlates);

  // Edges: how far away each of the six is, in km
  vec3 out_ = vec3(dot(at, D0), dot(at, D1), dot(at, D2)), apothem = vec3(radius * 0.8660254);
  vec3 toA = apothem - out_, toB = apothem + out_;

  // A fine bevel. It is only light on the surface: no triangles, and it can never flicker.
  float wide = 0.05 * radius, least = 1.3 * px, bevel = (1.0 - smoothstep(0.0, max(wide, least), edge)) * min(1.0, wide / least);
  vec3 size = abs(out_);
  vec2 outward = size.x >= max(size.y, size.z) ? D0 * sign(out_.x) : size.y >= size.z ? D1 * sign(out_.y) : D2 * sign(out_.z);
  normal.xy += outward * bevel * 0.75;

  // Shade in the corner under a higher neighbour, and the shadow that neighbour throws when it stands towards the sun.
  float ao = 1.0, lit = 1.0;
  if (dot(riseA + riseB, vec3(1.0)) > 0.0) {
    vec3 reach = vec3(0.30 * radius);
    vec3 closeA = (1.0 - exp(-riseA / 2.2)) * exp(-toA / reach), closeB = (1.0 - exp(-riseB / 2.2)) * exp(-toB / reach);
    ao = 1.0 - 0.62 * min(1.0, dot(closeA, vec3(1.0)) + dot(closeB, vec3(1.0)));
    vec2 towards = normalize(uSun.xy);
    vec3 speed = vec3(dot(towards, D0), dot(towards, D1), dot(towards, D2)), side = step(0.0, speed);
    vec3 way = mix(toB, toA, side) / max(abs(speed), 1e-3), rise = mix(riseB, riseA, side);
    float far = min(way.x, min(way.y, way.z)), high = way.x <= far ? rise.x : way.y <= far ? rise.y : rise.z;
    float shadow = high * length(uSun.xy) / uSun.z;
    if (high > 0.02) lit = smoothstep(shadow * 0.8 - px, shadow * 1.05 + px, far);
  }
  // And the long shadow of a mountain range.
  lit = min(lit, mix(1.0, range, plain * uRelief));

  vec3 color = shade(tone, normalize(normal), ao, mix(0.18, 1.0, lit)) + glow;

  // Dark joint between tiles
  float joint = fineLine(edge, 0.026 * radius, px);
  color *= 1.0 - joint * mix(0.62, 0.34, uPlates);

  // Borders of a marked region
  int region = regionOf(cell);
  if (region > 0 && uMark[1] + uMark[3] > 0.0) {
    vec3 a = mix(vec3(1e3), toA, flagsOf(bordersOf(cell))), b = mix(vec3(1e3), toB, flagsOf(bordersOf(cell) >> 3));
    a = min(a, b);
    float border = min(a.x, min(a.y, a.z));
    float hot = float(int(uMark[0]) == region) * uMark[1], held = float(int(uMark[2]) == region) * uMark[3], on = max(hot * 0.55, held);
    color *= 1.0 + 0.16 * hot + 0.12 * held;
    color += on * vec3(0.55, 0.62, 0.66) * (0.8 * fineLine(border - 0.05 * radius, 0.06 * radius, px * 1.3) + 0.10 * exp(-border / (0.4 * radius)));
  }
  return color;
}

vec3 face(uvec2 id, uvec4 cell, vec4 turn, vec3 riseA, vec3 riseB, vec2 at, float radius, float px, float range) {
  vec3 color;
  if (isWater(cell)) color = lake(cell, at, radius, px);
  else color = ground(id, cell, turn, riseA, riseB, at, radius, px, range);
  return color;
}

/** The side of a tile: cut ground, darker towards the foot. */
vec3 wall(uvec4 cell, float px) {
  int k = int(vSide);
  vec2 out_ = (k % 3 == 0 ? D0 : k % 3 == 1 ? D1 : D2) * (k < 3 ? 1.0 : -1.0);
  vec3 tone = mix(mix(toneOf(cell), uSlate, 0.25), uPlate[regionOf(cell)].rgb, uPlates);
  float band = sin(vWorld.z * 5.1 + 0.4 * sin(vWorld.x * 0.21) + 0.4 * sin(vWorld.y * 0.17)) * smoothstep(0.35, 0.08, px);
  tone *= (0.92 + 0.10 * band * (1.0 - uPlates));
  float lip = 1.0 - smoothstep(0.0, max(0.035 * RADIUS, px), vWall.x), foot = smoothstep(0.0, 0.16 * RADIUS + 0.5 * (vWall.x + vWall.y), vWall.y);
  return shade(tone * (1.0 + 0.55 * lip), vec3(out_, 0.0), mix(0.55, 1.0, foot));
}

void main() {
  float px = length(vec2(length(dFdx(vWorld)), length(dFdy(vWorld)))) * 0.72; // km for each pixel
  vec3 color;
  if (vSide >= 0.0) color = wall(vCell, px);
  else {
    float range = lieSeen(vWorld.xy).z;
    color = face(uvec2(vHex), vCell, vTurn, vRiseA, vRiseB, vAt, RADIUS, px, range);
    #if LEVEL == 1
      if (uDetail < 1.0) {
        // Start as the exact copy of the large tile under this point, joints included.
        ivec2 l = hexAt(vWorld.xy, LARGE_R);
        uvec4 cell = largeCell(l);
        if (isWater(cell) == isWater(vCell)) {
          vec3 before = face(uvec2(l), cell, turnOf(uvec2(l), cell), risesOf(cell.z) * uRelief * (1.0 - uPlates), risesOf(cell.z >> 12) * uRelief * (1.0 - uPlates),
            vWorld.xy - hexCenter(l, LARGE_R), LARGE_R, px, range);
          color = mix(before, color, settle(random(uvec2(vHex), 3u)));
        }
      }
    #endif
  }
  gl_FragColor = vec4(fadeOut(haze(color, vWorld.xy), vWorld.xy), uShown);
  #include <colorspace_fragment>
}`,bN=e=>xN(e.engine)(e);function xN(e){let{renderer:t}=e,n=function(e){let t=new ar(mA,mA,pA.length,{minFilter:lo,magFilter:ca,wrapS:xr,wrapT:xr,generateMipmaps:!0,depthBuffer:!1});return{texture:t.texture,ready:vA(e,t),dispose:()=>t.dispose()}}(t),r=new ej(t),i=function(e,t){let n=new cr(cj,lj,{minFilter:lo,magFilter:ca,generateMipmaps:!0,depthBuffer:!1}),r=new Et;r.format=yr,r.colorSpace=``,r.flipY=!1,r.minFilter=lo,r.magFilter=ca;let i=mj(r,n.texture,t.texture),a=(e,{radius:t})=>{let{n,split:r}=fj(e,t);return t/n*(2-r)};return{uniforms:i,ready:gj(e,r,n),update({scale:e,shown:t}){i.uTaller.value=pj(e),i.uFacets.value.set(a(Math.min(e,4),hi),a(e,_i)),i.uRanges.value=t(`relief`),i.uTrees.value=t(`plants`)*_a(e,K.trees),i.uSites.value.set(aa(e)/2,Er(e)/2)},dispose(){r.dispose(),n.dispose()}}}(t,r),a=oa();e.isCoarse=!e.isReady;let o=function(e,t,n){let{world:r,river:i}=function(){let e=new ArrayBuffer(60);new Uint32Array(e,0,oN).set([0,1,2,3]),new Uint8Array(e,32,oN).fill(r_.grass);let t=[hi,_i].map(({radius:e},t)=>({level:t,radius:e,cols:aN,rows:aN,count:oN,file:``,sparse:!1,chunks:[]})),n={version:0,built:``,regions:[``],states:[``],cover:[],relief:[],fields:iN,levels:t,sources:[]},[r,i]=t.map(t=>new o_(t,iN,e)),a=[r.grid.center(0),r.grid.center(1)];return{world:new s_(n,r,i),river:{name:``,rank:1,points:a}}}(),a={engine:e,world:r,cells:dA(r),patterns:t,depth:t,lie:n,sight:()=>new xj},o=va(r,[i]),s=[cN(a),gN(a),xM(a),uM(a),o],c=[];o.prepare();for(let{object:e}of s)e?.traverse(e=>{e instanceof hn&&e.material.defines?.LEVEL!==1&&c.push(e)});return{parts:c,dispose:()=>s.forEach(e=>e.dispose())}}(e,n.texture,i);for(let n of o.parts)t.compile(n,e.camera.three,e.scene);return Promise.allSettled([n.ready,i.ready,r.ready,a]),async e=>{let t=await SN(e,{patterns:n,clearings:r,lie:i,rivers:a});return o.dispose(),t}}async function SN(e,{patterns:t,clearings:n,lie:r,rivers:i}){let{engine:a,world:o}=e,s=dA(o),c=uN(s),l=new xj,u=null,d=-1,f={engine:a,world:o,cells:s,patterns:t.texture,depth:c,lie:r,sight:e=>(d!==a.stats.frames&&(l.look(e),r.update(e),u?.update(e),d=a.stats.frames),l)},p=await i,m=va(o,p);m.prepare();let h=[cN(f),gN(f),xM(f),uM(f),m];a.prepare(h).then(()=>{a.isCoarse=!1,a.invalidate()}),await Promise.all([t.ready,r.ready,n.ready,a.prepare(h,!0)]),n.draw({rivers:p}),u=rN(e,n);let g=0,_=()=>{m.prepare()&&(g=window.setTimeout(_,400))},v=[a.on(`ready`,()=>{g=window.setTimeout(_,3e3)}),()=>clearTimeout(g),()=>u.stop()],y=h[0],b=y.dispose.bind(y);return y.dispose=()=>{b();for(let e of v)e();for(let e of[t,c,r,n,s.large.texture,s.small.texture])e.dispose()},h}async function CN(e,t=new im(()=>e.invalidate())){let n=e.look===`hex`,r=n?xN(e):bN,i=await c_();e.ground=(e,t)=>i.ground(e,t);let a={engine:e,world:i,inputs:t},o=n?[[r],[a4]]:[[a4],[r]];for(let t of[...o,[to,vw,E9,bk,px,yT,w0,uv,m4]]){let r=(await Promise.all(t.map(e=>e(a)))).flat();await e.prepare(r,n&&!e.isReady),r.forEach(t=>e.add(t)),e.isReady||e.ready(),await new Promise(e=>setTimeout(e,40))}return i}var wN={status:`loading`,engine:null,inputs:null,complete:!1,error:null,slow:!1},TN=n()(()=>wN),EN=5e3,eP=new AbortController,tP=null,nP=!1;function rP(){let e=document.createElement(`canvas`).getContext(`webgl2`);return e?.getExtension(`WEBGL_lose_context`)?.loseContext(),!!e}function iP(){if(TN.getState().engine)return;let e;try{if(!rP())throw Error(`There is no WebGL 2.`);e=new bg}catch{TN.setState({...wN,status:`none`});return}let t=new im(()=>e.invalidate());eP=new AbortController,function(e,t){let n=0,r=(n,r)=>e.canvas.addEventListener(n,r,{signal:t});r(`webglcontextlost`,()=>{n=window.setTimeout(()=>TN.setState({status:`lost`}),EN)}),r(`webglcontextrestored`,aP),e.on(`ready`,()=>TN.setState({status:`ready`}));let i=!1;e.on(`slow`,()=>{i||TN.setState({slow:!0}),i=!0});let a=()=>{e.reducedMotion=ce(),e.invalidate()};a(),matchMedia(`(prefers-reduced-motion: reduce)`).addEventListener(`change`,a,{signal:t});let o=P.subscribe(a);t.addEventListener(`abort`,()=>{clearTimeout(n),o()})}(e,eP.signal),TN.setState({...wN,engine:e,inputs:t}),navigator.webdriver&&Object.assign(window,{barrelMap:{engine:e,inputs:t,app:D}}),CN(e,t).then(()=>{bP(e)&&TN.setState({complete:!0})},t=>{bP(e)&&TN.setState({status:`failed`,error:t})})}function aP(){(function(){let{engine:e}=TN.getState();e&&(eP.abort(),nP&&(tP={...e.camera.view}),nP=!1,e.dispose(),e.renderer.forceContextLoss(),TN.setState(wN))})(),iP()}var oP=3,sP=e=>e.camera.target.pitch<oP,cP=``,lP=e=>Sg(e.camera.target)===cP,uP=38,dP=e=>lP(e)&&sP(e)===(uP===0),fP=e=>pP(e,0,uP);function pP(e,t,n=sP(e)?0:38){let r=e.camera.home(n);if(cP=Sg(r),t!==0)return e.flyTo(r,t);e.camera.jump(r),e.invalidate()}function mP(e){let t=sP(e)?38:0;lP(e)?pP(e,.6,t):e.flyTo({pitch:t},.6)}var hP=1100;function gP(e,t,n){let r=lP(e),i=t?.map(e=>e[0])??[],a=t?.map(e=>e[1])??[],o=e=>{let t=Math.min(...e),n=Math.max(...e),r=Math.max(0,hP-(n-t))/2;return[t-r,n+r]},[s,c]=o(i),[l,u]=o(a);e.camera.subject=t?.length?[[s,l],[c,l],[c,u],[s,u]]:null,r&&pP(e,n)}function _P(e,[t,n],r){let{padding:{left:i,right:a,top:o,bottom:s},view:{pitch:c,bearing:l}}=e.camera,u=l*Math.PI/180,d=(a-i)/2/r,f=(o-s)/2/r/Math.max(Math.cos(c*Math.PI/180),.3);return{x:t+d*Math.cos(u)+f*Math.sin(u),y:n-d*Math.sin(u)+f*Math.cos(u),scale:r}}var vP=70;function yP(e,[t,n]){let{camera:r}=e,{left:i,right:a,top:o,bottom:s}=r.padding,c=r.screenOf(t,n,r.groundZ),l=(e,t,n)=>n>t?Math.max(t,Math.min(n,e)):(t+n)/2,u=l(c.x,i+vP,r.width-a-vP),d=l(c.y,o+vP,r.height-s-vP);if(c.depth>0&&u===c.x&&d===c.y)return;let f=c.depth>0?r.groundAt(c.x,c.y):null,p=r.groundAt(u,d);e.flyTo(f&&p?{x:r.view.x+f[0]-p[0],y:r.view.y+f[1]-p[1]}:_P(e,[t,n],r.view.scale),.6)}var bP=e=>TN.getState().engine===e,xP={line:`_line_1fq3g_2`,part:`_part_1fq3g_3`,space:`_space_1fq3g_9`,key:`_key_1fq3g_10`,scenario:`_scenario_1fq3g_11`,more:`_more_1fq3g_14`,list:`_list_1fq3g_18`,foot:`_foot_1fq3g_33`},Q=ps(),SP=()=>Q.jsxs(`svg`,{width:22,height:12,viewBox:`0 0 22 12`,"aria-hidden":`true`,children:[Q.jsx(`path`,{d:`M5.5 1 10.4 10H.6z`,fill:cm}),Q.jsx(`path`,{d:`M16.5 11 11.6 2h9.8z`,fill:sm})]}),CP=()=>Q.jsx(`svg`,{width:12,height:12,viewBox:`0 0 12 12`,"aria-hidden":`true`,children:Q.jsx(`path`,{d:`M6 .6 11.4 6 6 11.4.6 6z`,fill:om})}),wP=()=>Q.jsx(`svg`,{width:11,height:12,viewBox:`0 0 11 12`,"aria-hidden":`true`,children:Q.jsx(`circle`,{cx:5.5,cy:6,r:4.6,fill:dm})}),TP=()=>Q.jsxs(`svg`,{width:21,height:12,viewBox:`0 0 21 12`,"aria-hidden":`true`,children:[Q.jsx(`circle`,{cx:6,cy:6,r:5,fill:o4}),Q.jsx(`circle`,{cx:17,cy:6,r:3.2,fill:s4})]}),EP=e=>f.some(t=>t.id===e),eF=(e,t,n=`${t}s`)=>`${h(e,``,0)} ${e===1?t:n}`;function tF({mode:e,now:t,data:n,switches:r,onSwitch:i,hitOf:a,onPoint:o,onPick:s,ref:c}){let l=D(e=>e.product),u=ee().product(l),d=u?b(T(u)):`this product`,{alerts:f,events:m,weather:h}=t,g=f?.filter(e=>e.product===l),_=f?.filter(e=>e.product!==l)??[],v=new Set(h?.marks.map(e=>e.state)).size,S=(e,t)=>Q.jsx(ne,{checked:n_(r,e),onChange:t=>i({...r,[e]:t}),children:t}),w=e===`hex`&&n.gauges?.gauges.some(e=>typeof e.stock?.value==`number`)?n.gauges.period:void 0,E=e===`fundamentals`?void 0:n.network?.period,O=e===`terminal`||e===`fundamentals`?n.measure:null;return Q.jsxs(`footer`,{ref:c,className:xP.line,role:`group`,"aria-label":`What is out of the ordinary, and what the map shows`,children:[g&&Q.jsx(rF,{sign:Q.jsx(SP,{}),text:function(e,t){let n=e.filter(e=>e.fading).length,r=e.length-n,i=r?`${ym(r,`unusual figure`)} for ${t}`:`No unusual figures for ${t}`;return n?`${i}, ${ym(n,`alert`)} fading`:i}(g,d),isOn:n_(r,`alerts`),label:`Unusual figures`,children:e=>Q.jsxs(Q.Fragment,{children:[Q.jsxs(`header`,{children:[Q.jsx(`h3`,{children:`Unusual figures`}),g.some(e=>nm(e.region))&&S(`alerts`,`Show on the map`)]}),g.length?Q.jsx(`ul`,{children:g.map(e=>Q.jsx(aF,{alert:e,hit:a(`alerts`,e.id),onPoint:o},e.id))}):Q.jsxs(`p`,{children:[`Every weekly `,d,` figure is inside its usual range for the time of year.`]}),_.length>0&&Q.jsxs(Q.Fragment,{children:[Q.jsx(`h4`,{children:`Other products`}),Q.jsx(`ul`,{children:_.map(e=>Q.jsx(aF,{alert:e,hit:null,onPoint:o},e.id))})]}),Q.jsxs(`p`,{className:xP.foot,children:[`An alert starts when a weekly figure is far outside its usual range, and fades when it is back inside. Source: EIA`,f[0]&&`, week to ${p(f[0].at)}`,`. `,EP(`signals`)&&Q.jsx(re,{onClick:()=>{e(),D.getState().open(`signals`,{params:{tab:`anomalies`}})},children:`Open all alerts`})]})]})}),m&&Q.jsx(rF,{sign:Q.jsx(CP,{}),text:m.events.length?eF(m.events.length,`event`):`No events`,isOn:n_(r,`events`),label:`Disruptions and events`,children:e=>Q.jsxs(Q.Fragment,{children:[Q.jsxs(`header`,{children:[Q.jsx(`h3`,{children:`Disruptions and events`}),m.events.some(fm)&&S(`events`,`Show on the map`)]}),m.events.length?Q.jsx(`ul`,{children:m.events.map(t=>Q.jsx(iF,{event:t,hit:a(`events`,t.id),onPoint:o,onPick:()=>{e(),s(`events`,t.id)}},t.id))}):Q.jsx(`p`,{children:`The library has no event for these days.`}),Q.jsxs(`p`,{className:xP.foot,children:[nF(m.start,m.end),`. `,m.note]})]})}),h&&Q.jsx(rF,{sign:Q.jsx(wP,{}),text:h.available?v?`Weather alerts in ${eF(v,`state`)}`:`No weather alerts`:`Weather alerts unknown`,isOn:n_(r,`weather`),label:`Weather alerts`,children:e=>Q.jsxs(Q.Fragment,{children:[Q.jsxs(`header`,{children:[Q.jsx(`h3`,{children:`Weather alerts`}),h.marks.length>0&&S(`weather`,`Show on the map`)]}),h.available?h.marks.length?Q.jsxs(`table`,{children:[Q.jsx(`thead`,{children:Q.jsxs(`tr`,{children:[Q.jsx(`th`,{children:`State`}),Q.jsx(`th`,{children:`Most serious`}),Q.jsx(`th`,{children:`Alerts`}),Q.jsx(`th`,{children:`Last one ends`})]})}),Q.jsx(`tbody`,{children:h.marks.map(t=>Q.jsxs(`tr`,{onPointerEnter:()=>o(a(`weather`,t.id)),onPointerLeave:()=>o(null),children:[Q.jsx(`td`,{children:t.state_name}),Q.jsx(`td`,{children:Q.jsx(re,{onClick:()=>{e(),s(`weather`,t.id)},children:t.name})}),Q.jsx(`td`,{children:t.count}),Q.jsx(`td`,{children:t.ends_at?x(t.ends_at):`open`})]},t.id))})]}):Q.jsx(`p`,{children:`No alert is in effect that could disturb supply, demand or shipping.`}):Q.jsxs(`p`,{children:[h.reason,` That does not mean that there are no alerts.`]}),h.at_sea.length>0&&Q.jsxs(`p`,{className:xP.foot,children:[`At sea: `,h.at_sea.map(e=>`${e.name}, ${e.waters} (${e.count})`).join(`; `),`.`]}),Q.jsxs(`p`,{className:xP.foot,children:[h.note,` Source: `,Q.jsx(`a`,{href:h.source_url,target:`_blank`,rel:`noreferrer`,children:h.source}),h.retrieved_at&&`, read ${x(h.retrieved_at)}`,h.stale&&`. The service does not answer now, so this is the last copy`,`.`]})]})}),Q.jsx(`span`,{className:xP.space}),n.impact&&Q.jsxs(`span`,{className:xP.scenario,"data-tip":`The map writes the figures of the scenario beside the reported ones. Everything else on it is as reported.`,children:[Q.jsx(se,{of:`SCENARIO`}),n.impact.name,n.scenarioDate&&`, stocks on ${p(n.scenarioDate)}`]}),w&&Q.jsxs(`span`,{className:xP.key,"data-tip":`The bottom of the glass is the lowest week of ten years and the top is the highest. The pale line is the five-year average. ${p(w)}`,children:[Q.jsxs(`svg`,{width:12,height:14,viewBox:`0 0 12 14`,"aria-hidden":`true`,children:[Q.jsx(`rect`,{x:2,y:1,width:8,height:12,fill:`#11171b`,stroke:`#8b979e`,strokeWidth:.8}),Q.jsx(`rect`,{x:2.5,y:7,width:7,height:5.6,fill:lD(l)}),Q.jsx(`path`,{d:`M1 5h10`,stroke:`#eef3f5`,strokeWidth:1.2})]}),Q.jsxs(`span`,{children:[`Stocks in their ten-year range`,Q.jsxs(`span`,{className:xP.more,children:[`, line: five-year average, `,p(w)]})]})]}),O&&Q.jsxs(`span`,{className:xP.key,"data-tip":`${O.scale.ends[0]} at the left, ${O.scale.ends[1]} at the right. A region without a figure is hatched.`,children:[Q.jsx(`svg`,{width:O.scale.colours.length*9,height:8,"aria-hidden":`true`,children:O.scale.colours.map((e,t)=>Q.jsx(`rect`,{x:t*9,width:8,height:8,fill:e},t))}),O.title,O.period&&`, ${y(O.period,Tm[O.id].freq)}`]}),E&&Q.jsxs(`span`,{className:xP.key,children:[Q.jsx(`svg`,{width:20,height:6,"aria-hidden":`true`,children:Q.jsx(`rect`,{width:20,height:6,fill:l===`CRUDE`?ir.crude:ir.product,opacity:.85})}),`Movements, `,C(E)]})]})}var nF=(e,t)=>e.slice(0,7)===t.slice(0,7)?`${Number(e.slice(8))} to ${p(t)}`:`${p(e)} to ${p(t)}`;function rF({sign:e,text:t,isOn:n,label:r,children:i}){let a=J.useRef(null),[o,c]=J.useState(!1),l=()=>c(!1);return Q.jsxs(Q.Fragment,{children:[Q.jsxs(`button`,{ref:a,type:`button`,className:xP.part,"data-off":!n||void 0,"aria-expanded":o,"aria-haspopup":`dialog`,"data-tip":o?void 0:`${r}: see the list${n?``:`, or show them on the map`}`,onClick:()=>c(!o),children:[e,t]}),o&&Q.jsx(s,{anchor:a,onClose:l,side:`top`,align:`start`,gap:8,label:r,className:xP.list,children:i(l)})]})}function iF({event:e,hit:t,onPoint:n,onPick:r}){return Q.jsxs(`li`,{onPointerEnter:()=>n(t),onPointerLeave:()=>n(null),children:[Q.jsx(`strong`,{children:e.title}),Q.jsxs(`small`,{children:[e.category_name,e.place&&`, ${e.place}`,`. `,e.when,`.`]}),e.fact&&Q.jsxs(`p`,{children:[p(e.fact.date),`: `,e.fact.text,` `,Q.jsx(`a`,{href:e.fact.url,target:`_blank`,rel:`noreferrer`,children:e.fact.source})]}),e.note&&Q.jsx(`p`,{children:e.note}),Q.jsxs(`div`,{children:[fm(e)&&Q.jsx(re,{onClick:r,children:`Find it on the map`}),EP(`replay`)&&Q.jsx(re,{onClick:()=>D.getState().open(`replay`,{params:{event:e.id}}),children:`Replay these weeks`})]})]})}function aF({alert:e,hit:t,onPoint:n}){let r=ee(),i=`${nm(e.region)?Tp[e.region].name:`United States`} ${b(r.product(e.product)?.short??e.product)}: ${Sm(e).toLowerCase()}`;return Q.jsxs(`li`,{onPointerEnter:()=>n(t),onPointerLeave:()=>n(null),children:[Q.jsx(`strong`,{children:EP(`signals`)?Q.jsx(re,{onClick:()=>D.getState().open(`signals`,{product:e.product,region:e.region,params:{tab:`anomalies`,alert:e.id}}),children:i}):i}),Q.jsx(`p`,{children:e.headline})]})}var $={evidenceLine:`_evidenceLine_155w4_4`,factsHead:`_factsHead_155w4_7`,rows:`_rows_155w4_12`,detail:`_detail_155w4_16`,long:`_long_155w4_17`,factsFoot:`_factsFoot_155w4_19`,hint:`_hint_155w4_22`,tip:`_tip_155w4_26`,pin:`_pin_155w4_26`,away:`_away_155w4_29`,time:`_time_155w4_32`,play:`_play_155w4_33`,speed:`_speed_155w4_37`,track:`_track_155w4_39`,year:`_year_155w4_44`,past:`_past_155w4_45`,stocks:`_stocks_155w4_46`,over:`_over_155w4_47`,now:`_now_155w4_48`,reading:`_reading_155w4_49`,when:`_when_155w4_53`,foot:`_foot_155w4_56`,view:`_view_155w4_59`,layers:`_layers_155w4_69`,layer:`_layer_155w4_69`,idle:`_idle_155w4_77`,parts:`_parts_155w4_79`,panelFoot:`_panelFoot_155w4_82`,inView:`_inView_155w4_85`,tall:`_tall_155w4_94`,search:`_search_155w4_99`,results:`_results_155w4_105`,legend:`_legend_155w4_108`,keys:`_keys_155w4_109`,pair:`_pair_155w4_113`,scenarioKey:`_scenarioKey_155w4_117`,notes:`_notes_155w4_118`,sources:`_sources_155w4_127`,sourcesNote:`_sourcesNote_155w4_132`,sourcesHead:`_sourcesHead_155w4_133`,gone:`_gone_155w4_136`,goneNote:`_goneNote_155w4_137`,notices:`_notices_155w4_142`},oF=[[`region`,`Reporting regions`],[`storage`,`Regional stocks`],[`alert`,`Unusual figures`],[`event`,`Disruptions and events`],[`weather`,`Weather alerts`],[`hub`,`Market hubs`],[`refinery`,`Refineries`],[`flow`,`Movements`],[`pipeline`,`Pipelines`],[`waterway`,`Waterways`],[`port`,`Ports and docks`],[`terminal`,`Terminals`],[`rail`,`Rail terminals`],[`platform`,`Offshore platforms`],[`basin`,`Oil fields`],[`plant`,`Ethanol and biofuel plants`],[`storm`,`Storms`]],sF=30,cF=[120,800,2500,6e3],lF=e=>e.hit.kind===`storage`?{...e,name:nm(e.hit.id)?Tp[e.hit.id].name:e.name.replace(/^Stocks, /,``),size:e.size.split(`, `)[0]}:e,uF=(e,t)=>e.length===t.length&&e.every((e,n)=>e.hit.id===t[n].hit.id&&e.hit.layer===t[n].hit.layer&&e.size===t[n].size&&e.hit.x===t[n].hit.x),dF=new Set([`refinery`,`storage`,`terminal`,`port`,`rail`,`platform`,`plant`,`hub`,`event`,`weather`,`alert`]),fF=10;function pF({hit:{kind:e,x:t,y:n}},r){if(!dF.has(e))return!0;let i=r.screenOf(t,n,0),{left:a,bottom:o}=r.padding;return i.depth>0&&i.x>a-fF&&i.x<r.width+fF&&i.y>-10&&i.y<r.height-o+fF}function mF(e,t,...n){let[r,i]=J.useState([]);return J.useEffect(()=>{if(!e||!t)return;let n=[],r=()=>{let t=e.list().filter(t=>pF(t,e.camera));i(e=>uF(e,t)?e:t)},a=()=>{n.forEach(clearTimeout),n=cF.map(e=>window.setTimeout(r,e))};a();let o=[e.on(`view`,a),e.on(`mode`,a),e.on(`ready`,a)];return()=>{n.forEach(clearTimeout),o.forEach(e=>e())}},[e,t,...n]),r}function hF({engine:e,list:t,measure:n,onPoint:r,onPick:i}){let o=J.useRef(null),[s,c]=J.useState(``),l=J.useMemo(()=>{let[r,i,a,o]=e.camera.bounds(),s=wp.filter(e=>{let[t,n]=Tp[e].at;return t>r&&t<a&&n>i&&n<o}).map(e=>{let[t,r]=Tp[e].at,i=n?.regions[e]??n?.regions[e.slice(0,2)];return{hit:{kind:`region`,layer:`regions`,id:e,x:t,y:r,distance:0},name:Tp[e].name,size:i?.text??``,weight:0}}),c=!n&&t.some(e=>e.hit.kind===`storage`);return oF.map(([e,n])=>({kind:e,name:n,all:e===`region`?c?[]:s:t.filter(t=>t.hit.kind===e).map(lF)})).filter(e=>e.all.length)},[e,t,n]),u=l.flatMap(e=>e.all.slice(0,sF)),d=({hit:e})=>`${e.layer}/${e.id}`,f=u.some(e=>d(e)===s)?s:u[0]&&d(u[0]);return Q.jsxs(`div`,{ref:o,className:$.inView,onKeyDown:e=>{let t=[...o.current?.querySelectorAll(`button`)??[]],n=t.indexOf(document.activeElement),r={ArrowDown:n+1,ArrowUp:n-1,Home:0,End:t.length-1}[e.key];r===void 0||n<0||(e.preventDefault(),t[Math.max(0,Math.min(t.length-1,r))]?.focus())},children:[l.map(({kind:e,name:t,all:n})=>Q.jsxs(`section`,{"aria-label":t,children:[Q.jsxs(`h3`,{children:[t,Q.jsx(`span`,{children:n.length})]}),Q.jsx(`ul`,{children:n.slice(0,sF).map(t=>Q.jsx(`li`,{children:Q.jsxs(`button`,{type:`button`,className:a(e===`event`&&$.tall),tabIndex:d(t)===f?0:-1,onFocus:()=>{c(d(t)),r(t.hit)},onBlur:()=>r(null),onPointerEnter:()=>r(t.hit),onPointerLeave:()=>r(null),onClick:()=>i(t.hit),children:[Q.jsx(`span`,{"data-tip-cut":t.name,children:t.name}),Q.jsx(`small`,{children:t.size})]})},d(t)))}),n.length>sF&&Q.jsxs(`p`,{children:[n.length-sF,` more. Zoom in to list them.`]})]},e)),!l.length&&Q.jsx(`p`,{children:`Nothing in view has facts. Move or zoom the map.`})]})}var gF={observed:{name:`Observed`,about:`A figure that a public source reported.`},estimated:{name:`Estimated`,about:`Worked out by a model from reported figures.`,dash:`6 3`},illustrative:{name:`Illustrative`,about:`Drawn to help you read the map. No source reports it at that place or time.`,dash:`0.1 3.6`}};function _F({of:e,width:t=22}){return Q.jsx(`svg`,{width:t,height:8,viewBox:`0 0 ${t} 8`,"aria-hidden":`true`,className:$.evidenceLine,children:Q.jsx(`path`,{d:`M1.5 4H${t-1.5}`,fill:`none`,stroke:`currentColor`,strokeWidth:2,strokeDasharray:gF[e].dash,strokeLinecap:e===`illustrative`?`round`:`butt`})})}var vF=26;function yF({card:e,hint:t,onClose:n,children:r}){let{title:i,subtitle:o,evidence:s,note:c,rows:l,period:u,source:d}=e;return Q.jsxs(Q.Fragment,{children:[Q.jsxs(`header`,{className:$.factsHead,children:[Q.jsxs(`div`,{children:[Q.jsx(`strong`,{children:i}),o&&Q.jsx(`span`,{children:o})]}),n&&Q.jsx(ie,{small:!0,icon:`close`,label:`Close (Esc)`,onClick:n})]}),l.length>0&&Q.jsx(`dl`,{className:$.rows,children:l.map((e,t)=>Q.jsxs(`div`,{className:a(e.value.length>vF&&$.long),children:[Q.jsx(`dt`,{children:e.name}),Q.jsx(`dd`,{children:e.value}),e.detail&&Q.jsx(`dd`,{className:$.detail,children:e.detail})]},`${e.name} ${t}`))}),Q.jsxs(`footer`,{className:$.factsFoot,children:[s?Q.jsxs(`p`,{children:[Q.jsx(_F,{of:s,width:18}),gF[s].name,u&&`, ${b(u)}`]}):u&&Q.jsx(`p`,{children:u}),c&&Q.jsx(`p`,{children:c}),d&&Q.jsxs(`p`,{children:[`Source: `,d]}),t&&Q.jsx(`p`,{className:$.hint,children:t}),r]})]})}var bF=[`Market`,`Conditions`,`Movement`,`Industry`,`Land`,`Names`],xF=12,SF=Object.entries(wo);function CF({mode:e,measure:t,switches:n,isChanged:r,onSwitch:i,empty:o,dates:s}){let c=J.useMemo(()=>function(e){let t=SF.filter(([,t])=>!t.fixed&&!t.partOf&&t.modes[e]>0);return bF.map(e=>[e,t.filter(([,t])=>t.group===e)]).filter(([,e])=>e.length)}(e),[e]);return Q.jsxs(`div`,{className:$.layers,children:[c.map(([r,c])=>Q.jsxs(`fieldset`,{children:[Q.jsx(`legend`,{children:r}),c.map(([r,{name:c,note:l}])=>{let u=ah(r,t),d=n_(n,r),f=d?o[r]:void 0,p=f!==void 0&&f.length<=xF,m=d?SF.filter(([,t])=>t.partOf===r&&t.modes[e]>0):[],h=u?`${gF[u].name}. ${l??gF[u].about}`:l;return Q.jsxs(`div`,{className:a($.layer,f&&$.idle),"data-tip":h,children:[Q.jsxs(ne,{checked:d,onChange:e=>i({...n,[r]:e}),children:[c,u&&Q.jsxs(`span`,{className:`sr`,children:[`, `,gF[u].name.toLowerCase()]})]}),Q.jsxs(`span`,{children:[p?f:s[r],u&&Q.jsx(_F,{of:u,width:18})]}),f&&!p&&Q.jsx(`small`,{children:f}),m.length>0&&Q.jsx(`div`,{role:`group`,"aria-label":`Parts of ${c.toLowerCase()}`,className:$.parts,children:m.map(([e,{name:t}])=>Q.jsx(ne,{checked:n_(n,e),onChange:t=>i({...n,[e]:t}),children:t},e))})]},r)})]},r)),r&&Q.jsx(`p`,{className:$.panelFoot,children:Q.jsx(re,{onClick:()=>i({}),children:`Back to the usual layers`})})]})}var wF=[[`productLines`,`#6e9aa4`],[`crudeLines`,`#a87454`],[`gasLines`,`#8c86a8`]],TF=[{kind:`refinery`,name:`Refinery, sized by capacity`,tip:`The area follows the reported crude capacity.`,sign:Q.jsx(`circle`,{cx:7,cy:7,r:5,fill:`#cfd6da`,fillOpacity:.2,stroke:`#cfd6da`,strokeWidth:1.2})},{kind:`terminal`,name:`Terminal`,sign:Q.jsx(`rect`,{x:3,y:3,width:8,height:8,fill:`#87959c`,stroke:`#c3ced3`})},{kind:`port`,name:`Port or dock`,sign:Q.jsx(`path`,{d:`M7 2.4v8.8M4.4 4.6h5.2M2.6 8.2c.6 2 2.2 3.2 4.4 3.2s3.8-1.2 4.4-3.2`,fill:`none`,stroke:`#c3ced3`,strokeWidth:1.3})},{kind:`rail`,name:`Rail terminal`,sign:Q.jsx(`rect`,{x:1.5,y:5.2,width:11,height:3.6,fill:`#a89c88`})},{kind:`platform`,name:`Offshore platform`,sign:Q.jsx(`path`,{d:`M7 2.2 12 11H2z`,fill:`#6f858f`,stroke:`#d3dfe4`,strokeWidth:.8})},{kind:`plant`,name:`Biofuel plant`,sign:Q.jsx(`path`,{d:`M7 2 12 7l-5 5-5-5z`,fill:`#5f7038`,stroke:`#c9cfb2`})}],EF=16,eI=({children:e})=>Q.jsx(`svg`,{width:14,height:14,viewBox:`0 0 14 14`,"aria-hidden":`true`,children:e}),tI=({sign:e,name:t,tip:n,color:r})=>Q.jsxs(`span`,{className:$.pair,"data-tip":n,style:r?nI(r):void 0,children:[e,t]}),nI=e=>({"--line":e});function rI({shown:{title:e,scale:{colours:t,edges:n,unit:r,ends:i},period:a,id:o}}){let{evidence:s,freq:c}=Tm[o];return Q.jsxs(`li`,{children:[Q.jsxs(`b`,{children:[e,r&&`, ${r}`]}),s&&Q.jsx(tI,{tip:gF[s].about,sign:Q.jsx(_F,{of:s}),name:gF[s].name.toLowerCase()}),Q.jsx(`span`,{children:i[0]}),Q.jsxs(`svg`,{width:t.length*27,height:20,"aria-hidden":`true`,children:[t.map((e,t)=>Q.jsx(`rect`,{x:t*27,y:2,width:26,height:7,fill:e},t)),n.map((e,t)=>Q.jsx(`text`,{x:(t+1)*27-.5,y:19,textAnchor:`middle`,fill:`var(--ink-3)`,fontSize:10,children:h(e,``,Number.isInteger(e)?0:Number.isInteger(e*10)?1:2)},e))]}),Q.jsx(`span`,{children:i[1]}),Q.jsxs(`svg`,{width:14,height:9,"aria-hidden":`true`,children:[Q.jsx(`rect`,{width:14,height:9,fill:Z.blank}),Q.jsx(`path`,{d:`M-1 5 5 -1M2 9 11 0M8 10 15 3`,stroke:Z.hatch,strokeWidth:1.4})]}),Q.jsx(`span`,{children:`no data`}),a&&Q.jsx(`i`,{children:y(a,c)})]})}function iI({playback:e},t){let n=e?.month_of_week[t];return typeof n==`number`?e.months[n]:void 0}function aI({engine:e,mode:t,data:n,list:r,switches:i,isNarrow:a,ref:o,children:s,onClose:c}){let l=D(e=>e.product),u=Cs(e=>e.week===null?null:Math.floor(e.week)),d=new Set(r.map(e=>e.hit.kind)),f=new Set(r.map(e=>e.hit.layer)),m=t===`terminal`||t===`flows`,g=e=>n_(i,e)&&wo[e].modes[t]>0,_=l===`CRUDE`?ir.crude:ir.product,v=f.has(`flows`)||f.has(`trade`),y=g(`tankers`)&&f.has(`trade`)?e.get(`tankers`)?.perShip:void 0,b=y?`One ship: ${h(y,``,0)} kb/d`:void 0,x=!m&&d.has(`basin`),S=`One pumpjack: 100 kb/d`,w=u===null?void 0:n.playback?.dates[u],T=u===null?n.network?.period:iI(n,u),E=w??n.gauges?.period,O=v?function(e,t,n){let r=C3(e,t,{hex:0,terminal:0,fundamentals:0,flows:0,[n]:1}),i=w3(S3(e)*12);return[i,w3(i/2.5),w3(i/10)].map(e=>({kbd:e,pixels:e*r}))}(l,e.camera.view.scale,t).filter(e=>e.pixels<=EF):[],ee=a||n.impact!==null&&g(`scenario`),k=[];if(n.impact&&g(`scenario`)&&k.push(Q.jsxs(`li`,{children:[Q.jsxs(`b`,{className:$.scenarioKey,children:[`Scenario: `,n.impact.name]}),Q.jsxs(`span`,{children:[`model results`,n.scenarioDate&&` for ${p(n.scenarioDate)}`]})]},`scenario`)),n.resting&&g(`scenario`)&&k.push(Q.jsxs(`li`,{children:[Q.jsxs(`b`,{className:$.scenarioKey,children:[`Scenario: `,n.resting]}),Q.jsx(`span`,{children:`not on the map: it starts from the latest data`})]},`scenario`)),g(`measure`)&&n.measure?k.push(Q.jsx(rI,{shown:n.measure},`measure`)):g(`measure`)&&n.missing&&k.push(Q.jsxs(`li`,{children:[Q.jsx(`b`,{children:n.missing.title}),Q.jsxs(`span`,{children:[`no data. `,n.missing.why]})]},`measure`)),f.has(`storage`)){let e=n.gauges?.range_years,t=n.impact!==null&&g(`scenario`)&&Object.keys(n.impact.stocks).length>0;k.push(Q.jsxs(`li`,{"data-tip":`The bottom of the glass is the lowest week of the range and the top is the highest. ${t?`The striped level is the scenario, and the dashed line is the level without it.`:`The pale line is the five-year average.`}`,children:[Q.jsxs(eI,{children:[Q.jsx(`rect`,{x:3,y:1,width:8,height:12,fill:`#11171b`,stroke:`#8b979e`,strokeWidth:.8}),Q.jsx(`rect`,{x:3.5,y:7,width:7,height:5.6,fill:lD(l)}),Q.jsx(`path`,{d:`M2 5h10`,stroke:`#eef3f5`,strokeWidth:1.2,strokeDasharray:t?`2.6 1.4`:void 0})]}),Q.jsxs(`span`,{children:[`Stocks in their `,e?`${e===10?`ten`:e}-year `:``,`range`,t?`, dashed line: without the scenario`:!ee&&`, line: five-year average`]}),E&&Q.jsx(`i`,{children:p(E)})]},`storage`))}let A=TF.filter(({kind:e})=>d.has(e)&&(m||e===`refinery`));A.length&&k.push(Q.jsx(`li`,{children:A.map(({kind:e,name:t,tip:n,sign:r})=>Q.jsx(tI,{sign:Q.jsx(eI,{children:r}),name:a?t.split(`,`)[0]:t,tip:n},e))},`signs`));let j=d.has(`refinery`)&&t!==`fundamentals`?e.get(`refineries`)?.signs:void 0,M=e=>Q.jsx(eI,{children:Q.jsx(`circle`,{cx:7,cy:7,r:3.6,fill:e})});if(j&&(j.isShut||j.isPartlyShut||j.isDark&&!m)&&k.push(Q.jsxs(`li`,{children:[j.isShut&&Q.jsx(tI,{sign:m?Q.jsx(eI,{children:Q.jsx(`path`,{d:`m3 3 8 8m0-8-8 8`,stroke:b7.shutdown.fill,strokeWidth:2})}):M(b7.shutdown.fill),name:`Shut or closed`,tip:`A public report of the last 45 days says so, or the plant closed after EIA's yearly list. The state of all other plants is unknown.`}),j.isPartlyShut&&Q.jsx(tI,{sign:M(b7.partial.fill),name:`Partly shut`,tip:`A public report of the last 45 days says so.`}),j.isDark&&!m&&Q.jsx(tI,{sign:Q.jsx(eI,{children:Q.jsx(`path`,{d:`M1.5 12V8l3-1.6V8l3-1.6V8L10 6.4V2.5h2V12z`,fill:`#22282c`,stroke:`#66727a`,strokeWidth:.8})}),name:`Dark plant: idle or closed`})]},`plants`)),m&&d.has(`basin`)&&k.push(Q.jsx(`li`,{children:Q.jsx(tI,{sign:Q.jsx(eI,{children:Q.jsx(`rect`,{x:.8,y:3,width:12.4,height:8,rx:2.5,fill:aC,fillOpacity:.25,stroke:aC,strokeOpacity:.7})}),name:`Oil field`})},`fields`)),d.has(`hub`)&&k.push(Q.jsx(`li`,{children:Q.jsx(tI,{sign:Q.jsx(TP,{}),name:`Market hub, with or without a public price`,tip:`EIA publishes daily spot prices for a few places. The gap beside a price is to the Gulf Coast, or for WTI to Brent.`})},`hubs`)),x&&!a&&k.push(Q.jsx(`li`,{children:Q.jsx(`span`,{children:S})},`basins`)),d.has(`pipeline`)&&k.push(Q.jsxs(`li`,{"data-tip":`Marks move along a pipeline only where a source states its direction.`,children:[Q.jsx(`b`,{children:`Pipelines`}),wF.filter(([e])=>g(e)).map(([e,t])=>Q.jsx(tI,{color:t,sign:Q.jsx(_F,{of:`observed`,width:16}),name:wo[e].name},e))]},`pipelines`)),d.has(`waterway`)){let e=Cr(100);k.push(Q.jsx(`li`,{children:Q.jsx(tI,{tip:`Crude oil and products together, both ways, in 2023. U.S. Army Corps of Engineers`,sign:Q.jsx(`svg`,{width:20,height:8,"aria-hidden":`true`,children:Q.jsx(`rect`,{y:4-e/2,width:20,height:e,fill:ma})}),name:`Waterway, 100 million tons of petroleum a year`})},`waterways`))}g(`storms`)&&n.storms?.length&&k.push(Q.jsxs(`li`,{children:[Q.jsx(`b`,{children:`Storms`}),Q.jsx(`span`,{children:a?`by wind speed`:`size and colour follow wind speed`})]},`storms`)),(d.has(`alert`)||d.has(`event`)||d.has(`weather`))&&k.push(Q.jsxs(`li`,{children:[d.has(`alert`)&&Q.jsx(tI,{sign:Q.jsx(SP,{}),name:`Unusually high or low`,tip:`A figure far outside its usual range for the time of year`}),d.has(`event`)&&Q.jsx(tI,{sign:Q.jsx(CP,{}),name:`Event`,tip:`A disruption or another event, with a dated source`}),d.has(`weather`)&&Q.jsx(tI,{sign:Q.jsx(wP,{}),name:`Weather alert`,tip:`In effect now`})]},`conditions`));let N=n.impact?.alone&&g(`scenario`)&&g(`flows`)?Object.values(n.impact.movements):[];if(N.length){let e=N.map(e=>(e.scenario??0)-(e.base??0)),t=(e,t)=>Q.jsx(tI,{color:t,sign:Q.jsx(_F,{of:`estimated`,width:16}),name:e},e);k.push(Q.jsxs(`li`,{"data-tip":`The largest change always has the same width, and the others follow it. What does not change is not drawn. Flows shows every movement.`,children:[Q.jsx(`b`,{children:`Changed movements`}),e.some(e=>e<0)&&t(`fewer`,`#d4605a`),e.some(e=>e>0)&&t(`more`,_),Q.jsx(`i`,{children:`kb/d`})]},`changes`))}let te=(v||d.has(`pipeline`))&&Q.jsx(`li`,{children:Q.jsx(`i`,{children:`Speed has no meaning`})},`speed`);te&&a&&k.push(te),v&&k.push(Q.jsxs(`li`,{style:nI(_),children:[Q.jsx(`b`,{children:`Movements`}),Object.keys(gF).map(e=>Q.jsx(tI,{tip:gF[e].about,sign:Q.jsx(_F,{of:e}),name:gF[e].name.toLowerCase()},e)),O.map(({kbd:e,pixels:t})=>{let n=Math.max(t,.8);return Q.jsx(tI,{sign:Q.jsx(`svg`,{width:20,height:EF,"aria-hidden":`true`,children:Q.jsx(`rect`,{y:(EF-n)/2,width:20,height:n,fill:_,opacity:.85})}),name:h(e,``,0)},e)}),Q.jsxs(`i`,{children:[`kb/d`,T&&`, ${C(T)}`]})]},`flows`)),te&&!a&&k.push(te),b&&!a&&k.push(Q.jsxs(`li`,{"data-tip":`Barge tows on the rivers stand for the same amount.`,children:[Q.jsx(eI,{children:Q.jsx(`path`,{d:`M1.2 7.6h11.6l-1.8 3H3zM3.2 7.4V4.8h2v2.6`,fill:`#c9d4d8`})}),Q.jsxs(`span`,{children:[b,`, not a real vessel`]})]},`ships`));let ne=Object.entries(wo).filter(([e,r])=>r.note&&g(e)&&(f.has(e)||e===`measure`&&n.measure||e===`scenario`&&n.impact||e===`tankers`&&b||e===`tiles`&&t===`hex`));return Q.jsxs(`footer`,{ref:o,className:$.legend,"aria-label":`Legend`,children:[Q.jsx(`ul`,{className:$.keys,children:k}),Q.jsxs(`div`,{children:[Q.jsx(oI,{layers:ne,product:l,measure:n.measure,gaps:n.gaps,remarks:n.remarks,isPlaying:u!==null,counts:a?{tankers:b,basins:x?S:void 0}:{}}),s,Q.jsx(ie,{small:!0,icon:`close`,label:`Hide the legend`,onClick:c})]})]})}function oI({layers:e,product:t,measure:n,gaps:r,remarks:i,isPlaying:a,counts:o}){let c=J.useRef(null),[l,u]=J.useState(!1);return Q.jsxs(Q.Fragment,{children:[Q.jsx(ae,{ref:c,quiet:!0,small:!0,"aria-expanded":l,onClick:()=>u(!l),children:`Notes`}),l&&Q.jsxs(s,{anchor:c,onClose:()=>u(!1),side:`top`,align:`end`,gap:(c.current?.getBoundingClientRect().top??0)-(c.current?.closest(`footer`)?.getBoundingClientRect().top??0)+6,label:`Notes on what is on the map`,className:$.notes,children:[Q.jsx(`h3`,{children:`What is on the map now`}),Q.jsxs(`dl`,{children:[a&&Q.jsxs(`div`,{children:[Q.jsx(`dt`,{children:`History`}),Q.jsx(`dd`,{children:`Stocks and utilization change by week, movements by month. Refineries and oil fields stay the same while time runs, and the pipelines are those of today.`})]}),r.length>0&&Q.jsxs(`div`,{children:[Q.jsx(`dt`,{children:`Not published`}),r.map(e=>Q.jsx(`dd`,{children:e},e))]}),e.map(([e,{name:r,note:a}])=>{let s=ah(e,n?.id);return Q.jsxs(`div`,{children:[Q.jsxs(`dt`,{children:[r,s&&Q.jsxs(Q.Fragment,{children:[Q.jsx(_F,{of:s,width:18}),Q.jsx(`small`,{children:gF[s].name})]})]}),Q.jsxs(`dd`,{children:[o[e]&&`${o[e]}. `,a,e===`measure`&&n&&` ${n.title}: ${b(ih(n.id,t))}`,i[e]&&` ${i[e]}`]})]},e)})]})]})]})}var sI=(e,t)=>t?e===`scenario`?`none active`:e===`next`?`no estimate`:e===`ahead`?`no forecast`:`not published`:e===`scenario`?`model`:e===`next`?`estimate`:e===`ahead`?`forecast`:Tm[e].freq===`M`?`month`:`week`;function cI({value:e,product:t,regions:n,more:r,only:i,onChange:a}){let o=(i??Em).map(e=>{let a=n&&wh(e,n,r);return{value:e,label:rh(e,t),group:i?void 0:Tm[e].group,hint:sI(e,a),disabled:!!a}}),s=n&&wh(e,n,r);return Q.jsx(`span`,{"data-tip":s?`No data. ${s}`:ih(e,t),children:Q.jsx(l,{label:`Measure on the map`,value:e,options:o,onChange:a,width:206})})}var lI=`barrel.map`,uI={mode:`hex`,moving:!0,legend:!0,panel:null},dI=n()(function(){try{let{mode:e,moving:t,legend:n,panel:r}=JSON.parse(localStorage.getItem(lI)??`{}`);return{mode:pg.find(t=>t===e)??uI.mode,moving:t??uI.moving,legend:n??uI.legend,panel:r===`layers`||r===`list`||r===`watch`?r:null}}catch{return uI}});dI.subscribe(({mode:e,moving:t,legend:n,panel:r})=>{try{localStorage.setItem(lI,JSON.stringify({mode:e,moving:t,legend:n,panel:r}))}catch{}});var fI={bar:`_bar_wb44k_2`,mode:`_mode_wb44k_3`,compact:`_compact_wb44k_13`},pI={hex:{label:`Hex World`,about:`The country as a scale model: terrain, plants, tanks and ships`,path:`M8 1.7 13.5 4.9v6.3L8 14.3l-5.5-3.1V4.9zM2.5 4.9 8 8.1l5.5-3.2M8 8.1v6.2`},terminal:{label:`Terminal`,about:`The clean map: true coasts and borders, sites and pipelines`,path:`M2.5 4.3 6 2.8l4 1.6 3.5-1.6v9L10 13.3l-4-1.6-3.5 1.6zM6 2.8v8.9M10 4.4v8.9`},fundamentals:{label:`Fundamentals`,about:`One measure, with one colour for each reporting region`,path:`M2.5 13.5V9.2h3.2v4.3M6.4 13.5V5.6h3.2v7.9M10.3 13.5V2.5h3.2v11M1.5 13.5h13`},flows:{label:`Flows`,about:`Movements between regions, sea lanes and pipelines`,path:`M2 12.4c4.6 0 3.4-7.6 8-7.6h3.6M11 2.2l2.7 2.6L11 7.4`}};function mI({mode:e,onChange:t,compact:n=!1,keys:r=!0}){return i(`1`,`Map: ${pI.hex.label}`,()=>t(`hex`),r),i(`2`,`Map: ${pI.terminal.label}`,()=>t(`terminal`),r),i(`3`,`Map: ${pI.fundamentals.label}`,()=>t(`fundamentals`),r),i(`4`,`Map: ${pI.flows.label}`,()=>t(`flows`),r),Q.jsx(`div`,{role:`radiogroup`,"aria-label":`Map mode`,className:a(fI.bar,n&&fI.compact),onKeyDown:n=>{let r={ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[n.key];if(!r)return;n.preventDefault();let i=(pg.indexOf(e)+r+pg.length)%pg.length;t(pg[i]),n.currentTarget.children[i]?.focus()},children:pg.map((i,a)=>Q.jsxs(`button`,{type:`button`,role:`radio`,"aria-checked":i===e,"aria-label":pI[i].label,tabIndex:i===e?0:-1,"data-tip":`${n&&i!==e?`${pI[i].label}. `:``}${pI[i].about}${r?`. Key ${a+1}`:``}`,className:fI.mode,onClick:()=>{i!==e&&t(i)},children:[Q.jsx(c,{path:pI[i].path,size:14}),(!n||i===e)&&Q.jsx(`span`,{children:pI[i].label})]},i))})}var hI={plain:`_plain_d9i5p_2`},gI={x0:-3120,y0:-330,x1:2360,y1:3240},_I=[`tightness`,`next`,`scenario`],vI=Object.keys(Tm).filter(e=>!_I.includes(e));function yI(){let e=D(e=>e.product),t=D(e=>e.region),n=D(e=>e.at),r=D(e=>e.hoverRegion),{selectRegion:i,hover:o}=D.getState(),[s,c]=d(`measure`,`normal`),l=eh(s)&&!_I.includes(s)?s:`normal`,u=E(`/api/regions`,{product:e,at:n}),f=_({queryKey:[`geo`,`states`],queryFn:x1,staleTime:1/0}),p=J.useMemo(()=>f.data&&function(e){let t=([e,t])=>`${e.toFixed(1)} ${(-t).toFixed(1)}`;return Object.fromEntries(wp.map(n=>[n,e.filter(e=>e.region===n).flatMap(({polygons:e})=>e.flat()).map(e=>`M${e.map(t).join(`L`)}Z`).join(``)]))}(f.data),[f.data]),m=u.data,g=J.useMemo(()=>m?Ch(l,m):null,[m,l]);if(u.error)return Q.jsx(le,{error:u.error,onRetry:()=>void u.refetch()});if(f.error)return Q.jsx(le,{error:f.error,title:`The outlines of the states did not load`,onRetry:()=>void f.refetch()});if(!p||!m)return Q.jsx(F,{rows:8});let v=g?.regions.P1?[`P1`,`P2`,`P3`,`P4`,`P5`]:wp,{scale:b}=g??{},x=g?.title??Tm[l].name;return Q.jsxs(`figure`,{className:a(hI.plain,ue(u.isPlaceholderData)),"aria-label":`${x} by region`,children:[Q.jsxs(`figcaption`,{children:[Q.jsx(cI,{value:l,product:m.product,regions:m,more:{},only:vI,onChange:c}),Q.jsx(`span`,{children:ih(l,m.product)})]}),Q.jsxs(`svg`,{viewBox:`${gI.x0} ${-gI.y1} ${gI.x1-gI.x0} ${gI.y1-gI.y0}`,role:`group`,children:[Q.jsx(`defs`,{children:Q.jsx(`pattern`,{id:`plain-none`,width:60,height:60,patternUnits:`userSpaceOnUse`,patternTransform:`rotate(45)`,children:Q.jsx(`path`,{d:`M0 0V60`})})}),wp.map(e=>Q.jsx(`path`,{d:p[e],fill:(g?.regions[e]??g?.regions[e.slice(0,2)])?.color??`url(#plain-none)`,"data-chosen":em(e,t)||void 0,"data-lit":r!==null&&em(e,r)||void 0},e)),v.map(e=>{let[t,n]=Tp[e].at,r=g?.regions[e],{name:a}=Tp[e],s=r?.text??`no data`;return Q.jsxs(`g`,{role:`button`,tabIndex:0,"aria-label":`${a}, ${Ep(e)}: ${x}, ${s}${r?.detail?`, ${r.detail}`:``}`,onClick:()=>i(e),onKeyDown:t=>{(t.key===`Enter`||t.key===` `)&&(t.preventDefault(),i(e))},onPointerEnter:()=>o(e),onPointerLeave:()=>o(null),onFocus:()=>o(e),onBlur:()=>o(null),children:[tm(e).map(e=>Q.jsx(`path`,{d:p[e]},e)),Q.jsxs(`text`,{x:t,y:-n,children:[Q.jsx(`tspan`,{x:t,dy:-60,children:a}),Q.jsx(`tspan`,{x:t,dy:105,children:s}),r?.detail&&Q.jsx(`tspan`,{x:t,dy:75,children:r.detail})]})]},e)})]}),b&&Q.jsxs(`p`,{children:[Q.jsxs(`span`,{children:[x,b.unit&&`, ${b.unit}`]}),Q.jsx(`span`,{children:b.ends[0]}),b.colours.map((e,t)=>Q.jsx(`i`,{style:{background:e},children:t<b.edges.length&&Q.jsx(`small`,{children:h(b.edges[t],``,+!Number.isInteger(b.edges[t]))})},e)),Q.jsx(`span`,{children:b.ends[1]}),g?.period&&Q.jsx(`span`,{children:y(g.period,Tm[l].freq)}),Q.jsx(`span`,{children:`Source: EIA`})]})]})}var bI=()=>f.some(e=>e.id===`balance`)&&Q.jsx(ae,{onClick:()=>D.getState().open(`balance`),children:`Open the balance tables`}),xI={none:[`This browser cannot draw the full map.`,`The map needs WebGL 2. It may be switched off in the browser's settings, or the graphics driver may be too old.`],lost:[`The graphics chip stopped the map.`,`It did not come back by itself. Your product, region, date and scenario are safe.`],failed:[`The map did not load.`,`A file of the map is missing or damaged.`]};function SI({status:e,hasFigures:t,children:n}){let[r,i]=xI[e];return Q.jsxs(`div`,{className:$.gone,children:[Q.jsxs(`div`,{className:$.goneNote,role:`status`,children:[Q.jsxs(`p`,{children:[Q.jsx(`b`,{children:r}),` `,i,` `,t?`The plain map below has the same figures for the regions, and the tables have all others.`:`The figures are in the tables.`]}),e!==`none`&&Q.jsx(ae,{icon:`reset`,onClick:aP,children:`Try again`}),bI(),n]}),t&&Q.jsx(yI,{})]})}function CI({troubles:e,isSlow:t,onTerminal:n}){return!e.length&&!t?null:Q.jsxs(`div`,{className:$.notices,role:`status`,children:[t&&Q.jsxs(`div`,{children:[Q.jsx(`p`,{children:`This computer draws Hex World slowly, even at the lowest picture quality. Terminal shows the same figures and is lighter.`}),Q.jsxs(`p`,{children:[Q.jsx(re,{onClick:()=>{TN.setState({slow:!1}),n()},children:`Use Terminal`}),Q.jsx(re,{onClick:()=>TN.setState({slow:!1}),children:`Stay here`})]})]}),e.map(({what:e,error:t,retry:n})=>Q.jsx(`div`,{children:Q.jsxs(`p`,{children:[Q.jsxs(`b`,{children:[e,` did not load.`]}),` `,t.message,` `,Q.jsx(re,{onClick:n,children:`Try again`})]})},e))]})}function wI({plants:e,onGo:t}){let n=ee(),[r,i]=J.useState(!1),[a,l]=J.useState(``),u=J.useRef(null),d=J.useRef(null),f=_({queryKey:[`geo`,`places`],queryFn:mo,enabled:r,staleTime:1/0}),p=J.useMemo(()=>[...Ta(n.regions,e),...f.data??[]],[n,e,f.data]),m=J.useMemo(()=>a.trim()?ua(p,a).slice(0,40):p.slice(0,24),[p,a]),h=()=>{i(!1),l(``)},g=e=>{h(),d.current?.blur(),t(e)},v=_e(m,g);return Q.jsxs(`div`,{ref:u,className:$.search,role:`search`,children:[Q.jsx(c,{name:`search`,size:14}),Q.jsx(`input`,{ref:d,role:`combobox`,"aria-label":`Find a place on the map`,"aria-expanded":r,"aria-autocomplete":`list`,"aria-controls":r?v.id:void 0,"aria-activedescendant":r&&m.length?`${v.id}-${v.active}`:void 0,placeholder:`Find a place`,autoComplete:`off`,spellCheck:!1,value:a,onFocus:()=>{v.setActive(0),i(!0)},onBlur:h,onChange:e=>{l(e.target.value),v.setActive(0),i(!0)},onKeyDown:e=>{r&&v.onKey(e)}}),r&&Q.jsx(s,{anchor:u,onClose:()=>{h(),d.current?.blur()},align:`end`,className:$.results,children:Q.jsx(o,{options:m,active:v.active,id:v.id,label:`Places`,onPick:g,onActive:v.setActive,empty:f.isFetching?`Loading ports, terminals, pipelines and cities`:`Nothing on the map is called "${a}".`})})]})}var TI=`EIA, Weekly Petroleum Status Report`,EI=`EIA, Petroleum Supply Monthly`,eL={tightness:{note:`The score is BARREL's own work, from reported figures.`},next:{source:`BARREL's weekly estimate`,note:`The expected change is an estimate. The figures under it are reported.`,when:e=>`week to ${p(e)}`},ahead:{source:`BARREL's forecast`,note:`The forecast is BARREL's own work. The figures under it are reported.`,when:e=>`week to ${p(e)}`},scenario:{source:`BARREL's scenario model`,note:`The scenario figure is the result of a model. The figures under it are reported.`,when:e=>`on ${p(e)}`}},tL=e=>e.length>2?e.slice(0,2):null;function nL(e,{regions:t,playback:n,measure:r},i,a,o){if(!nm(e))return null;let{name:s}=Tp[e],c=Ep(e),l=tL(e),u=[],d=new Set,f=t?.regions.find(t=>t.id===e)?.stocks??null,m=i===null?null:n?.stocks.find(t=>t.id===e),h=m?n.unit:f?.unit??`MMbbl`,g=m?m.values[i]??null:f?.value??null,_=m?n.dates[i]:t?.weekly_period,v=m?rL(g,m.values[i-1]):f?.change??null,b=m?m.deviation_pct[i]??null:f?.deviation_pct??null,x=a?o?.regions[e]??o?.regions[l??``]:void 0;x&&u.push({name:o.regions[e]?o.title:`${o.title}, all of ${Ep(l)}`,value:`${x.text} ${o.unit}`.trim(),detail:x.detail});let S=a?r:null,C=S?eL[S.id]:void 0;if(S&&!(S.id===`stocks`&&S.regions[e])){let t=S.regions[e],n=t?void 0:l?S.regions[l]:void 0,r=t??n,{freq:i}=Tm[S.id];u.push({name:n?`${S.title}, all of ${Ep(l)}`:S.title,value:r?.text??`no data`,detail:[r?.detail,r?.period&&(C?.when?C.when(r.period):i===`M`&&y(r.period,i))].filter(Boolean).join(`, `)||void 0}),C?C.source&&d.add(C.source):d.add(i===`M`?EI:TI)}return(g!==null||S?.id!==`stocks`)&&u.push({name:`Stocks`,value:sE(g,h)}),g!==null&&(d.add(TI),v!==null&&S?.id!==`change`&&u.push({name:`Change on the week`,value:`${O(v,h,h===`MMbbl`?3:void 0)} ${h}`}),b!==null&&S?.id!==`normal`&&u.push({name:`Against the five-year average`,value:`${O(b,`%`)}%`})),{title:s,subtitle:`Reported for ${c}`,evidence:C?`estimated`:`observed`,rows:u,note:C?.note,period:_?`week to ${p(_)}`:void 0,source:[...d].join(`; `)||void 0,ref:(m?null:f?.ref)??void 0}}var rL=(e,t)=>e===null||typeof t!=`number`?null:e-t,iL=async()=>{let e=await us(`manifest.json`);if(!e.ok)throw Error(`The list of sources did not load (${e.status}).`);return await e.json()};function aL(){let[e,t]=J.useState(!1),n=_({queryKey:[`geo`,`credits`],queryFn:iL,enabled:e,staleTime:1/0});return Q.jsxs(Q.Fragment,{children:[Q.jsx(ae,{quiet:!0,small:!0,"aria-haspopup":`dialog`,onClick:()=>t(!0),children:`Sources`}),e&&Q.jsx(I,{title:`Sources of the map`,width:960,onClose:()=>t(!1),children:n.error?Q.jsx(le,{error:n.error,onRetry:()=>void n.refetch()}):n.data?Q.jsxs(Q.Fragment,{children:[Q.jsx(`p`,{className:$.sourcesNote,children:`Figures come from the U.S. Energy Information Administration. Each tooltip names its report and its period. Weather alerts come live from the National Weather Service and active storms from the National Hurricane Center. Each event names its own sources.`}),Q.jsxs(`p`,{className:$.sourcesNote,children:[`Credits: `,n.data.attribution.join(`; `),`.`]}),Q.jsxs(`table`,{className:$.sources,children:[Q.jsx(`thead`,{children:Q.jsxs(`tr`,{children:[Q.jsx(`th`,{scope:`col`,children:`Part of the map`}),Q.jsx(`th`,{scope:`col`,children:`Source`}),Q.jsx(`th`,{scope:`col`,children:`Edition`}),Q.jsx(`th`,{scope:`col`,children:`Licence`})]})}),n.data.layers.map(({id:e,title:t,retrieved:n,sources:r})=>Q.jsx(`tbody`,{children:r.map((e,i)=>Q.jsxs(`tr`,{children:[i===0&&Q.jsxs(`th`,{scope:`rowgroup`,rowSpan:r.length,children:[t,Q.jsxs(`small`,{children:[`Copied on `,p(n)]})]}),Q.jsxs(`td`,{children:[Q.jsx(`a`,{href:e.url,target:`_blank`,rel:`noreferrer`,children:e.source}),e.citation&&Q.jsx(`small`,{children:e.citation})]}),Q.jsx(`td`,{children:e.vintage}),Q.jsx(`td`,{children:e.licence})]},e.source))},e))]}),Q.jsx(`h3`,{className:$.sourcesHead,children:`What no open source offers`}),Q.jsx(`table`,{className:$.sources,children:Q.jsx(`tbody`,{children:n.data.unavailable.map(({what:e,why:t,instead:n})=>Q.jsxs(`tr`,{children:[Q.jsx(`th`,{scope:`row`,children:e}),Q.jsx(`td`,{children:t}),Q.jsx(`td`,{children:n})]},e))})})]}):Q.jsx(F,{rows:10})})]})}var oL=`M5 3.2v9.6L12.6 8z`,sL=`M5.2 3.5v9M10.8 3.5v9`,cL=450;function lL({data:e,regions:t,gap:n,children:r}){let a=D(e=>e.at),{week:o,playing:s,speed:l}=Cs(),u=function(e){let t=D(e=>e.region),n=ee(),r=e?.regions.find(e=>e.id===t&&e.stocks?.ref)??e?.regions.find(e=>e.id===`US`),i=r?.stocks?.ref?gs(r.stocks.ref)?.body:void 0,{data:a,isPlaceholderData:o}=E(`/api/series`,{keys:i??``,start:`2016-01-01`},{enabled:!!i}),s=i&&!o?a?.lines[0]:void 0;return s&&r&&e?{line:s,name:`${n.region(r.id)?.short??r.short} ${(n.product(e.product)?.short??``).toLowerCase()} stocks`}:null}(t),[d,f]=oe(),[m,h]=J.useState(null),g=J.useRef(0),_=J.useRef(a),y=e?e.dates.length-1:0,b=e?function(e,t){let n=e.dates.length-1;if(!t||t<k.W)return n;let r=e.dates.indexOf(A(t,`W`));return r>=0?r:t<e.dates[0]?0:n}(e,a):0,x=Math.min(Math.floor(o??b),y),S=t=>{if(clearTimeout(g.current),!e)return Es();_.current=dg(e,t),Cs.setState({week:t,playing:!1,held:!1}),D.getState().set({at:_.current})},C=J.useRef(S);J.useEffect(()=>{C.current=S});let w=()=>{if(!e)return;if(s)return S(x);let t=o??b;Cs.setState({week:t>=y?0:t,playing:!0,held:!1})},T=e=>{clearTimeout(g.current),Cs.setState({week:e,playing:!1,held:!0}),g.current=window.setTimeout(()=>C.current(e),cL)};i(` `,s?`Stop the history on the map`:`Play ten years of history on the map`,w,!!e),J.useEffect(()=>s&&y?Ts(y,()=>C.current(y)):void 0,[s,y]),J.useEffect(()=>{a!==_.current&&(_.current=a,Es())},[a]),J.useEffect(()=>()=>{clearTimeout(g.current),Es()},[]);let O=e=>y?e/y*f.width:0,j=J.useMemo(()=>e&&u&&f.width?function(e,t,n){let r=new Map(t.dates.map((e,n)=>[e,t.values[n]??null])),i=e.map(e=>r.get(e)??null),a=i.filter(e=>e!==null),o=Math.min(...a),s=Math.max(...a),c=e.length-1;if(!a.length)return null;let l=``,u=``,d=0,f=!1,p=e=>(e/c*n).toFixed(1);return i.forEach((e,t)=>{if(e!==null){let n=`${p(t)} ${(uL-(e-o)/(s-o||1)*14).toFixed(1)}`;f||(d=t),l+=`${f?`L`:`M`}${n}`,u+=f?`L${n}`:`M${p(t)} 46L${n}`,f=!0}f&&(e===null||t===c)&&(u+=`L${p(e===null?t-1:t)} 46H${p(d)}Z`,f=!1)}),{line:l,area:u}}(e.dates,u.line,f.width):null,[e,u?.line,f.width]),N=J.useMemo(()=>e?e.dates.flatMap((t,n)=>n>0&&t.slice(0,4)!==e.dates[n-1].slice(0,4)?[{year:t.slice(0,4),i:n}]:[]):[],[e]),te=e=>{let t=e.currentTarget.getBoundingClientRect();h(Math.max(0,Math.min(y,Math.round((e.clientX-t.left)/t.width*y))))},ne=m??x,re=e&&u?u.line.values[u.line.dates.indexOf(e.dates[ne])]:null;return Q.jsxs(`div`,{className:$.time,role:`group`,"aria-label":`Time`,children:[Q.jsx(`button`,{type:`button`,className:$.play,disabled:!e,"aria-label":s?`Stop`:`Play ten years of history`,"data-tip":s?`Stop here (Space)`:`Play ten years of history (Space)`,onClick:w,children:Q.jsx(c,{path:s?sL:oL,size:16})}),Q.jsxs(`div`,{className:$.speed,"data-tip":`Weeks of history in one second`,children:[Q.jsx(M,{small:!0,label:`Weeks a second`,value:`${l}`,onChange:e=>Cs.setState({speed:Number(e)}),options:Ss.map(e=>({value:`${e}`,label:`${e}`}))}),Q.jsx(`span`,{children:`weeks/s`})]}),Q.jsx(`div`,{ref:d,className:$.track,onPointerMove:te,onPointerLeave:()=>h(null),children:e?Q.jsxs(Q.Fragment,{children:[Q.jsxs(`svg`,{width:f.width,height:f.height,"aria-hidden":`true`,children:[j&&Q.jsx(`path`,{d:j.area,className:$.past,style:{clipPath:`inset(0 ${Math.max(0,f.width-O(x)).toFixed(1)}px 0 0)`}}),N.map(({year:e,i:t})=>Q.jsxs(`g`,{children:[Q.jsx(`path`,{d:`M${O(t).toFixed(1)} 0V46`,className:$.year}),f.width/N.length>34&&Q.jsx(`text`,{x:O(t)+4,y:42,children:e})]},e)),j&&Q.jsx(`path`,{d:j.line,className:$.stocks}),m!==null&&m!==x&&Q.jsx(`path`,{d:`M${O(m).toFixed(1)} 0V46`,className:$.over}),Q.jsx(`path`,{d:`M${O(x).toFixed(1)} 0V46`,className:$.now})]}),Q.jsx(`p`,{className:$.reading,"data-side":O(ne)>f.width/2?`left`:`right`,children:u?Q.jsxs(Q.Fragment,{children:[u.name,m!==null||o!==null?Q.jsxs(Q.Fragment,{children:[`, `,p(e.dates[ne]),`: `,Q.jsx(`b`,{children:v(re,u.line.unit)})]}):null]}):null}),Q.jsx(`input`,{type:`range`,min:0,max:y,step:1,value:x,"aria-label":`Week on the map`,"aria-valuetext":`Week to ${p(e.dates[x])}`,onChange:e=>T(Number(e.target.value)),onPointerUp:()=>{Cs.getState().held&&S(x)},onBlur:()=>{Cs.getState().held&&S(x)}})]}):Q.jsx(`p`,{className:$.reading,children:n??`Loading the history`})}),Q.jsxs(`div`,{className:$.when,children:[Q.jsx(`b`,{children:e?p(e.dates[x]):a?p(a):``}),e&&(x<y||o!==null)?Q.jsx(ae,{quiet:!0,small:!0,onClick:()=>S(y),children:`Latest`}):Q.jsx(`span`,{children:`latest week`})]}),r&&Q.jsx(`div`,{className:$.foot,children:r})]})}var uL=32,dL={refinery:[.6,.8,.45],port:[.35,.3,.3],terminal:[.35,.3,.3],rail:[.3,.25,.25],platform:[.25,.4,.2],plant:[.3,.35,.25],basin:[.25,.3,.2],event:[.2,.25,.2],weather:[.2,.2,.2],hub:[.2,.2,.2],alert:[.7,1.3,.3]},fL=12,pL=14,mL=8,hL=10;function gL(e,{kind:t,x:n,y:r},i){let{camera:a}=e,{scale:o}=a.view,s=e.ground?.(n,r),c=s?(s.z0+(s.z1-s.z0)*U.uDetail.value)*U.uRelief.value:0,l=a.screenOf(n,r,c),u=0,d=0,f=0;return t===`storage`&&i?[u,d,f]=[.45,1.15,.45].map(e=>e*Er(o)*o):dL[t]&&([u,d,f]=i?dL[t].map(e=>e*ao(o)*o):[fL,fL,fL]),{left:l.x-u,right:l.x+u,top:l.y-d,bottom:l.y+f}}function _L(e,t,[n,r],[i,a],o=0){let s=e=>Math.max(mL,Math.min(e,i-n-mL)),c=s((e.left+e.right)/2-n/2);for(let s of[a-o,a]){let a=Math.max(mL,Math.min(t-r*.3,s-r-mL)),o=[[e.right+hL,a],[e.left-hL-n,a],[c,e.top-hL-r],[c,e.bottom+hL]].find(([e,t])=>e>=mL&&e+n<=i-mL&&t>=mL&&t+r<=s-mL);if(o)return o}return[s(e.right+hL),Math.max(mL,Math.min(t-r*.3,a-r-mL))]}var vL=12,yL=46;function bL(e,[t,n],[r,i],[a,o],s=0,c=-1){let[l,u,d,f]=[t+hL,t-hL-r,n-yL-i,n+hL],p=n-i*.3,m=t-r/2;return[[l,f],[u,f],[l,d],[u,d],[m,f],[m,d],[l,p],[u,p]].map(([l,u],d)=>{let f=[(e=>Math.max(mL,Math.min(e,a-r-mL)))(l),(e=>Math.max(mL,Math.min(e,o-s-i-mL)))(u)],p=f[0]<t+hL/2&&f[0]+r>t-hL/2&&f[1]<n+hL/2&&f[1]+i>n-hL/2;return{place:d,at:f,cost:e.filter(([e,t])=>e>f[0]&&e<f[0]+r&&t>f[1]&&t<f[1]+i).length+(p?1e3:0)-(d===c?4:0)}}).reduce((e,t)=>t.cost<e.cost?t:e)}function xL(e,t,n,r){let i=J.useRef(null);return J.useLayoutEffect(()=>{let a=i.current,o=a.parentElement,s=r?void 0:e.get(t.layer)?.path?.(t.id),c=0,l=0,u=-1,d=()=>{let{clientWidth:i,clientHeight:c}=o,l=r?.current,d=gL(e,t,n),f=!l&&(d.right<0||d.left>i||d.bottom<0||d.top>c),p=l&&{left:l[0]-pL,right:l[0]+pL,top:l[1]-pL,bottom:l[1]+pL},m=t.kind in dL||t.kind===`storage`,h=p?m?{left:Math.min(d.left,p.left),right:Math.max(d.right,p.right),top:Math.min(d.top,p.top),bottom:Math.max(d.bottom,p.bottom)}:p:d,g=[a.offsetWidth,a.offsetHeight],_=[i,c],v=e.camera.padding.bottom,y=s?.length?bL(function(e,t){let{camera:n}=e,r=[],i=([e,t])=>e>=0&&t>=0&&e<=n.width&&t<=n.height;for(let e of t){let t=null;for(let[a,o]of e){let{x:e,y:s,depth:c}=n.screenOf(a,o,n.groundZ),l=[e,s];if(c<=0){t=null;continue}let u=t?Math.min(400,Math.ceil(Math.hypot(e-t[0],s-t[1])/vL)):1;for(let n=1;n<=u;n++){let a=n/u,o=t?[t[0]+(e-t[0])*a,t[1]+(s-t[1])*a]:l;i(o)&&r.push(o)}t=l}}return r}(e,s),[d.left,d.top],g,_,v,u):null;y&&(u=y.place);let[b,x]=y?.at??_L(h,l?l[1]:(d.top+d.bottom)/2,g,_,v);a.style.transform=`translate(${Math.round(b)}px, ${Math.round(x)}px)`,a.classList.toggle($.away,f)},f=()=>{d(),c=performance.now()<l?requestAnimationFrame(f):0},p=()=>{l=performance.now()+250,c||=requestAnimationFrame(f)},m=e=>{let t=o.getBoundingClientRect();r&&(r.current=[e.clientX-t.left,e.clientY-t.top]),d()};d();let h=new ResizeObserver(d),g=e.on(`view`,p);return h.observe(a),h.observe(o),r&&o.addEventListener(`pointermove`,m),()=>{cancelAnimationFrame(c),h.disconnect(),g(),o.removeEventListener(`pointermove`,m)}},[e,t,n,r]),i}function SL({engine:e,hit:t,isSolid:n,card:r,hint:i,pointer:a}){let o=xL(e,t,n,a);return Q.jsx(`div`,{ref:o,className:$.tip,...a?{"aria-hidden":!0}:{role:`status`},children:Q.jsx(yF,{card:r,hint:i})})}function CL({engine:e,hit:t,isSolid:n,card:r,onClose:i,children:a}){let o=xL(e,t,n,null);return Q.jsx(`div`,{ref:o,className:$.pin,role:`dialog`,"aria-label":r.title,children:Q.jsx(yF,{card:r,onClose:i,children:a})})}var wL=500,TL=Object.entries(wo).filter(([,e])=>!e.fixed).map(([e])=>e);function EL(e,t,n,r=!1){let[i,a]=d(`map`,``),[o,s]=d(`v`,``),[c,l]=d(`layers`,``),u=dI(e=>e.mode),f=(r?null:Tg(i))??t??u,p=J.useCallback(e=>{a(e===t?``:e),t||dI.setState({mode:e})},[t,a]);J.useEffect(()=>{t||i===f&&u===f||p(f)},[t,i,f,u,p]);let m=J.useRef(null);J.useEffect(()=>{e&&(e.setMode(f,m.current!==e||ce()),m.current=e)},[e,f]);let h=J.useRef(``);J.useEffect(()=>{if(!e)return;let t=0,n=()=>s(h.current=dP(e)?``:Sg(e.camera.view)),r=()=>{clearTimeout(t),t=window.setTimeout(n,wL)},i=e.on(`view`,r);return r(),()=>{clearTimeout(t),i()}},[e,s]),J.useEffect(()=>{if(!e||o===h.current)return;h.current=o;let t=wg(o);if(!t)return fP(e);o!==Sg(e.camera.view)&&(e.camera.jump(t),e.invalidate())},[e,o]);let g=J.useMemo(()=>t_(c,n),[c,n]);J.useEffect(()=>{if(e)for(let t of TL)e.toggle(t,g[t]??null)},[e,g]);let _=J.useCallback(e=>l(e_(e,n)),[l,n]);return{mode:f,setMode:p,first:wg(o),switches:g,isChanged:c!==``,setSwitches:_}}var eR=80,tR=520,nR=160,rR=26,iR=`M2.6 7.7 8 3l5.4 4.7M4.2 6.6v6.4h7.6V6.6`,aR=`M3.5 8h9`,oR=`M5.4 4v8M10.6 4v8`,sR=`M1.8 5.4c2-1.9 4-1.9 6.2 0s4.2 1.9 6.2 0M1.8 10.6c2-1.9 4-1.9 6.2 0s4.2 1.9 6.2 0`,cR=1.6;function lR({engine:e,onHome:t,keys:n,isStatic:r=!1}){let[{bearing:a,isFlat:o},s]=J.useState(()=>uR(e)),l=dI(e=>e.moving),u=P(e=>e.motion);J.useEffect(()=>{let t=()=>s(t=>{let n=uR(e);return n.bearing===t.bearing&&n.isFlat===t.isFlat?t:n});return t(),e.on(`view`,t)},[e]);let d=t=>{e.camera.zoomBy(t),e.invalidate()},f=()=>mP(e);i(`r`,`Show the whole country`,t,n),i(`t`,o?`Tilt the map`:`Look straight down on the map`,f,n);let p=u===`off`||e.reducedMotion;return Q.jsxs(`div`,{className:$.view,role:`group`,"aria-label":`View`,children:[Q.jsxs(`div`,{children:[Q.jsx(`button`,{type:`button`,"aria-label":`Zoom in`,"data-tip":`Zoom in (+)`,onClick:()=>d(cR),children:Q.jsx(c,{name:`plus`,size:14})}),Q.jsx(`button`,{type:`button`,"aria-label":`Zoom out`,"data-tip":`Zoom out (-)`,onClick:()=>d(1/cR),children:Q.jsx(c,{path:aR,size:14})})]}),Q.jsxs(`div`,{children:[Q.jsx(`button`,{type:`button`,"aria-label":o?`Tilt the map`:`Look straight down`,"data-tip":o?`Tilt the map (T)`:`Look straight down (T)`,onClick:f,children:o?`3D`:`2D`}),Q.jsx(`button`,{type:`button`,"aria-label":`Turn north up`,"data-tip":a===0?`North is up`:`Turn north up`,disabled:a===0,onClick:()=>e.flyTo({bearing:0},.6),children:Q.jsxs(`svg`,{width:14,height:14,viewBox:`0 0 16 16`,"aria-hidden":`true`,style:{transform:`rotate(${-a}deg)`},children:[Q.jsx(`path`,{d:`M8 1.5 11 8H5z`,fill:`currentColor`}),Q.jsx(`path`,{d:`M8 14.5 5 8h6z`,fill:`none`,stroke:`currentColor`,strokeWidth:1.1})]})}),Q.jsx(`button`,{type:`button`,"aria-label":`Show the whole country`,"data-tip":`Show the whole country (R)`,onClick:t,children:Q.jsx(c,{path:iR,size:14})})]}),!r&&Q.jsx(`div`,{children:Q.jsx(`button`,{type:`button`,"aria-label":l?`Stop all movement`:`Let the map move`,"aria-pressed":!l,disabled:p,"data-tip":p?`Movement is off in the settings of BARREL or of this computer.`:l?`Stop ships and flow marks`:`Let ships and flow marks move`,onClick:()=>dI.setState({moving:!l}),children:Q.jsx(c,{path:l?oR:sR,size:14})})})]})}function uR(e){return{bearing:Math.round(xg(e.camera.view.bearing))+0,isFlat:sP(e)}}var dR={watch:`_watch_1ns82_2`,add:`_add_1ns82_3`,name:`_name_1ns82_6`,star:`_star_1ns82_8`,none:`_none_1ns82_12`,foot:`_foot_1ns82_13`};function fR(){let[e,t]=ys(),n=vs(),{hover:r}=D.getState(),{data:i}=t;return t.error?Q.jsx(le,{error:t.error,title:`The watchlist could not be loaded`,onRetry:()=>void t.refetch()}):i?Q.jsxs(`div`,{className:a(dR.watch,ue(t.isPlaceholderData)),children:[Q.jsx(`div`,{className:dR.add,children:Q.jsx(bs,{list:e,width:236})}),Q.jsx(`ul`,{children:e.rows.map(t=>Q.jsxs(`li`,{onPointerEnter:()=>r(nm(t.region)?t.region:null),onPointerLeave:()=>r(null),children:[_s(t.link.workspace)?Q.jsx(`button`,{type:`button`,className:dR.name,"data-tip":t.sentence??t.link.label,onClick:()=>n(t.link),children:t.name}):Q.jsx(`span`,{className:dR.name,children:t.name}),Q.jsx(`button`,{type:`button`,className:dR.star,"aria-label":`Stop watching ${t.name}`,"data-tip":`Take it off the list`,onClick:()=>e.drop(t.id),children:Q.jsx(xs,{on:!0})}),Q.jsxs(`p`,{children:[Q.jsx(N,{of:t.value,digits:j(t.unit),missing:t.reason??void 0,showUnit:!0}),t.change&&Q.jsx(te,{value:t.change.value,unit:t.unit,digits:j(t.unit),tip:`Change on the week${t.date?`, to ${p(t.date)}`:``}`}),t.date&&t.date!==i.week&&Q.jsx(`small`,{children:m(t.date)})]})]},t.id))}),!e.rows.length&&Q.jsx(`p`,{className:dR.none,children:i.note??`Nothing is on the list yet.`}),Q.jsxs(`p`,{className:dR.foot,children:[`Change on the week. EIA, week to `,p(i.week),e.rows.some(e=>/^(price|spread)\./.test(e.id))&&`, and spot prices with their own date`,`.`]})]}):Q.jsx(F,{rows:8})}var pR={stage:`_stage_1o18d_2`,frame:`_frame_1o18d_3`,picture:`_picture_1o18d_5`,top:`_top_1o18d_8`,space:`_space_1o18d_10`,toggles:`_toggles_1o18d_11`,measure:`_measure_1o18d_17`,panel:`_panel_1o18d_19`,right:`_right_1o18d_20`,bottom:`_bottom_1o18d_21`,corner:`_corner_1o18d_24`,loading:`_loading_1o18d_27`,come:`_come_1o18d_31`},mR={flows:!1,trade:!1,tankers:!1,measure:!1,storage:!1,basins:!1,platforms:!1,terminals:!1,rail:!1,ports:!1,refineries:!1},hR={overview:{mode:null,tools:!1,time:!1,line:!0,layers:{alerts:!0,events:!0}},full:{mode:null,tools:!0,time:!0,layers:{alerts:!0,events:!0}},flows:{mode:`flows`,tools:!0,time:!1},scenario:{mode:`hex`,tools:!0,time:!1,changes:!0,layers:{basins:!1,platforms:!1,trade:!1}},replay:{mode:`hex`,tools:!0,time:!1,layers:{storms:!0}},specs:{mode:`terminal`,tools:!1,time:!1,plain:!0,flat:!0,layers:{...mR,pipelines:!1,rivers:!1,scenario:!1}},sourcing:{mode:`terminal`,tools:!1,time:!1,own:!0,layers:{...mR,pipelines:!1,scenario:!1}},network:{mode:`terminal`,tools:!1,time:!1,own:!0,layers:{...mR,measure:!0,flows:!0,trade:!0,pipelines:!1,rivers:!1}},refineries:{mode:`terminal`,tools:!1,time:!1,layers:{...mR,refineries:!0,pipelines:!1,scenario:!1}}},gR={width:640,height:380},_R={width:420,height:240},vR=460,yR={legend:52,line:28},bR=1080,xR=5,SR={hub:`hubs`,waterway:`waterways`,plant:`biofuels`},CR=f.some(e=>e.id===`signals`);function wR({preset:e,height:t,measure:n,scenario:r,routes:a=null,areas:o=null,plants:s=null,places:c=null,highlight:l=null,onSelect:m,onPoint:h,history:g,foot:v,corner:x}){let S=J.useMemo(()=>typeof l==`string`?{kind:`flow`,id:l}:l,[l]),w=hR[e],{status:T,engine:O,inputs:k,complete:A,slow:j}=TN(),M=D(e=>e.product),N=D(e=>e.region),te=D(e=>e.refinery),ne=D(e=>e.context),ie=D(e=>e.hoverRegion),{moving:se,legend:P,panel:ce}=dI(),{mode:F,setMode:le,first:ue,switches:I,isChanged:de,setSwitches:fe}=EL(O,w.mode,w.layers,w.plain),pe=g!==void 0,me=pe?Eh:void 0,[he,ge]=d(`measure`,`normal`),_e=eh(he)&&(!me||me.includes(he))?he:`normal`,ve=(F===`terminal`||F===`fundamentals`)&&n_(I,`measure`),L=function(e,t){let n=D(e=>e.product),r=D(e=>e.region),i=D(e=>e.at),a=D(e=>e.asOf),o=typeof t.history==`object`?t.history:void 0,s=o!==void 0,c=s?null:i,l={enabled:e!==null&&o!==null,asOf:o?.asOf},u={...l,enabled:l.enabled&&!s},d=E(`/api/map/refineries`,void 0,l),f=E(`/api/map/basins`,{at:c},l),p=ee().product(n),m=!p||p.stock_regions.some(e=>e!==`US`),h=E(`/api/regions`,{product:n,at:c},u),g=E(`/api/map/gauges`,{product:n,at:c},{...l,enabled:l.enabled&&m}),v=E(`/api/flows/network`,{product:n,at:c,scope:`all`,by_mode:!0},l),y=E(`/api/signals/tightness/board`,{at:c??void 0},{enabled:u.enabled&&t.measure===`tightness`}),x=E(`/api/nowcast`,{at:c??void 0},{enabled:u.enabled&&t.measure===`next`}),S=os({queries:cg.map(e=>{let r={product:n,region:e,weeks:13,at:c??void 0,as_of:a??void 0};return{queryKey:[`/api/forecast/fan`,null,r],queryFn:({signal:e})=>ds(`/api/forecast/fan`,r,void 0,e),enabled:u.enabled&&t.measure===`ahead`}})}),C=S.every(e=>!e.isPending),w=S.map(e=>e.data),T=J.useMemo(()=>C?w.flatMap(e=>e??[]):null,[C,...w]),O=E(`/api/map/playback`,{product:n},{enabled:u.enabled&&t.history===!0}),k=E(`/api/map/hubs`,{product:n,at:c},{enabled:u.enabled&&t.hubs}),A=E(`/api/hazards`,void 0,{enabled:u.enabled&&t.storms,timeless:!0}),j=_({queryKey:[`geo`,`storms.json`],queryFn:ag,enabled:u.enabled&&t.storms,staleTime:1/0}),M=e=>e.data&&!e.error&&e.data.product===n?e.data:null,N={regions:s?null:M(h),gauges:M(g),network:M(v),playback:s?o?.data?.product===n?o.data:null:M(O)},te=ss(),ne=t.scenario===void 0&&!s?te:null,re=ng(t.scenario)?t.scenario:null,ie=ne?ne.result:ng(t.scenario)?null:t.scenario??null,ae=Cs(e=>e.week!==null),oe=c===null&&!ae&&!s,se=ie&&!oe?ie.overlay.name:null,P=!!t.alone,ce=J.useMemo(()=>re??(ie&&oe?tg(ie,n,d.data,P):null),[re,ie,oe,n,d.data,P]),F=typeof t.measure==`string`&&eh(t.measure)?t.measure:null,le=typeof t.measure==`object`?t.measure:null,ue=Cs(e=>s&&e.week!==null?Math.floor(e.week):null),I=J.useMemo(()=>({board:y.data,nowcast:x.data,fans:T,result:oe?ie:null,resting:se}),[y.data,x.data,T,ie,oe,se]),de=J.useMemo(()=>F?s?N.playback&&ue!==null?eg(F,N.playback,Math.min(ue,N.playback.dates.length-1)):null:N.regions?Ch(F,N.regions,I):null:null,[F,s,ue,N.playback,N.regions,I]),fe=function(e,t,n,r){let i=D(e=>e.asOf)??void 0,a=`2016-01-01`,o=r&&e!==null&&!Eh.includes(e),s=e?ug[e]:void 0,c=E(`/api/signals/tightness/history`,{start:a,products:t},{enabled:o&&e===`tightness`}),l=n&&(e===`production`||e===`imports`)?Th(e,n).join(`,`):``,u=E(`/api/series`,{keys:l,start:a},{enabled:o&&!!l}),d=os({queries:cg.map(e=>{let n={product:t,region:e,freq:`M`,periods:lg,as_of:i};return{queryKey:[`/api/balance`,null,n],queryFn:({signal:e})=>ds(`/api/balance`,n,void 0,e),enabled:o&&!!s}})}),f=os({queries:cg.map(n=>{let r={product:t,region:n,start:a,as_of:i};return{queryKey:[`/api/flows/dependency`,null,r],queryFn:({signal:e})=>ds(`/api/flows/dependency`,r,void 0,e),enabled:o&&e===`surplus`}})}),p=d.map(e=>e.data),m=f.map(e=>e.data?.history.find(e=>e.id===`production_cover`)),h=f.every(e=>!e.isPending);return J.useMemo(()=>{if(!o)return null;if(e===`tightness`)return c.data&&!c.isPlaceholderData?{freq:`W`,dates:c.data.dates,regions:Object.fromEntries(c.data.tracks.filter(e=>e.product===t).map(e=>[e.region,e.scores]))}:null;if(e===`surplus`){let e=[...new Set(m.flatMap(e=>e?.dates??[]))].sort();return h?{freq:`M`,dates:e,regions:Object.fromEntries(m.flatMap((t,n)=>{let r=new Map(t?.dates.map((e,n)=>[e,t.values[n]??null]));return t?[[cg[n],e.map(e=>r.get(e)??null)]]:[]}))}:null}if(l){let e=u.isPlaceholderData?void 0:u.data?.lines,t=[...new Set(e?.flatMap(e=>e.dates))].sort();return e?{freq:`W`,dates:t,regions:Object.fromEntries(e.map(e=>{let n=new Map(e.dates.map((t,n)=>[t,e.values[n]??null]));return[e.key.slice(e.key.lastIndexOf(`.`)+1),t.map(e=>n.get(e)??null)]}))}:null}let n=p.find(e=>e);if(!n||p.some(e=>!e))return null;let r=[...n.periods].sort();return{freq:`M`,dates:r,regions:Object.fromEntries(p.map(e=>{let t=new Map(e.periods.map((t,n)=>[t,e.rows.find(e=>e.id===s)?.values[n]??null]));return[e.region,r.map(e=>t.get(e)??null)]}))}},[o,e,t,s,l,c.data,c.isPlaceholderData,u.data,u.isPlaceholderData,h,...p,...m])}(F,n,N.regions,ae&&!s),pe=F===`tightness`&&!y.data||F===`next`&&!x.data||F===`ahead`&&!T||F===`scenario`&&!!ne?.isRunning,me=F&&N.regions&&!de&&!pe?{title:rh(F,n),why:wh(F,N.regions,I)??`No region has a figure for this date.`}:null,he=N.playback?.dates.at(-1)??N.gauges?.period??null,ge=c??he,_e=J.useMemo(()=>{if(!t.storms)return null;if(s)return o&&N.playback&&ue!==null?o.storms(ue):null;if(!ge)return null;let e=!c&&!a,n=j.data?rg(j.data,ge):[];return e&&A.data?[...n,...ig(A.data)]:n},[t.storms,s,o,N.playback,ue,ge,c,a,j.data,A.data]);J.useEffect(()=>{e?.set({product:n,region:r})},[e,n,r]);let ve=t.plants,L=J.useMemo(()=>d.data&&ve?{...d.data,refineries:d.data.refineries.filter(e=>ve.has(e.id))}:d.data??null,[d.data,ve]);J.useEffect(()=>{e?.set({refineries:L,basins:f.data??null})},[e,L,f.data]),J.useEffect(()=>{e?.set({scenario:ce})},[e,ce]),J.useEffect(()=>{e?.set({storms:_e})},[e,_e]);let ye=t.hubs&&!ae&&!k.isPlaceholderData?M(k):null;J.useEffect(()=>{e?.set({hubs:ye})},[e,ye]);let R=![h,g,v].some(e=>e.isFetching&&e.isPlaceholderData),be=Cs(e=>e.week!==null&&!e.playing&&!e.held);J.useEffect(()=>{be&&R&&Cs.setState({week:null})},[be,R]);let xe=s?null:de?.map??null,Se=s?void 0:de?.scale,z=!!F&&!le&&(s||!!de);J.useEffect(()=>{if(!e)return;let t=s?{gauges:null,network:null,runs:null,measure:le,playback:null}:{gauges:N.gauges,network:N.network,runs:N.regions&&og(N.regions),measure:le??xe,playback:null};if(!ae){e.set(t);return}let n=N.playback;if(!n){e.set({...t,playback:null});return}let r=-1,i=()=>{let{week:t}=Cs.getState();if(t===null)return;let i=Math.min(t,n.dates.length-1),a=Math.floor(i);e.set({playback:{data:n,week:i}}),a!==r&&(r=a,e.set({runs:sg(n,a),measure:z?eg(F,n,a,Se,fe).map:le}))};return e.set({gauges:N.gauges,network:N.network}),i(),Cs.subscribe(i)},[e,s,ae,N.gauges,N.network,N.regions,N.playback,xe,Se,z,le,F,fe]);let Ce=[[`Refineries`,d],[`Oil fields`,f],[`Regional figures`,h],[`Stocks`,g],[`Movements`,v],[`Tightness scores`,y],[`Expected stock changes`,x],[`History`,O],[`Market hubs`,k],[`Active storms`,A]],we=e=>e.status>=400&&e.status<500,Te=Ce.flatMap(([e,t])=>t.error&&!we(t.error)?[{what:e,error:t.error,retry:()=>void t.refetch()}]:[]);j.error&&Te.push({what:`Past storms`,error:{message:j.error.message,status:0},retry:()=>void j.refetch()}),ne?.error&&Te.push({what:`Scenario`,error:ne.error,retry:ne.retry});let Ee=[...new Set([...m?[]:[`EIA does not publish weekly regional stocks of ${b(p.name)}.`],...Ce.flatMap(([,e])=>e.error&&we(e.error)?[e.error.message]:[])])];return{...N,measure:de,missing:me,more:I,impact:ce,resting:se,scenarioDate:ce&&ie?ie.overlay.end:null,storms:_e,hubs:ye,troubles:Te,gaps:Ee,remarks:{refineries:d.data?.note??void 0,basins:f.data?.note??void 0,hubs:k.data?.missing?.text},busy:!!ne?.isRunning||Ce.some(([,e])=>e.isFetching)}}(k,{measure:n===void 0?_e:n,storms:w.tools&&n_(I,`storms`),hubs:n_(I,`hubs`)&&wo.hubs.modes[F]>0,scenario:r,alone:!!w.changes&&F!==`flows`,plants:s,history:pe?g:w.time}),ye=function(e,t){let n=D(e=>e.at),r=D(e=>e.asOf),i=D(e=>e.freq),a=Cs(e=>e.week!==null),o=n===null&&r===null,s=e!==null,c=E(`/api/map/events`,{at:n,freq:n?i:void 0},{enabled:s&&t.events}),l=E(`/api/signals/anomalies`,{status:`active`,at:n??void 0},{enabled:s&&t.alerts}),u=E(`/api/map/weather`,void 0,{enabled:s&&t.weather&&o,timeless:!0}),d=(e,t)=>t&&e.data&&!e.isPlaceholderData&&!e.error?e.data:null,f=J.useMemo(()=>({events:d(c,t.events),weather:d(u,t.weather&&o),alerts:d(l,t.alerts)?.alerts??null}),[c,u,l,t.events,t.weather,t.alerts,o]);J.useEffect(()=>{e?.set(a?{events:null,weather:null,alerts:null}:f)},[e,a,f.events,f.weather,f.alerts]),J.useEffect(()=>()=>e?.set({events:null,weather:null,alerts:null}),[e]);let p=[[`Events`,c],[`Unusual figures`,l],[`Weather alerts`,u]].flatMap(([e,t])=>t.error&&!(t.error.status>=400&&t.error.status<500)?[{what:e,error:t.error,retry:()=>void t.refetch()}]:[]);return{...f,isLive:o,troubles:p}}(k,{events:!pe&&(!!w.line||n_(I,`events`)),weather:!pe&&(!!w.line||n_(I,`weather`)),alerts:!pe&&(!!w.line||n_(I,`alerts`))});J.useEffect(iP,[]),J.useEffect(()=>{k?.set({routes:a})},[k,a]),J.useEffect(()=>{k?.set({areas:o})},[k,o]),J.useEffect(()=>()=>k?.set({routes:null,areas:null}),[k]),J.useEffect(()=>{O?.play(se)},[O,se]);let R=J.useRef(null),be=J.useRef(null),[xe,Se]=oe(),z=J.useCallback(e=>(R.current=e,xe(e)),[xe]),Ce=w.plain?_R:gR,we=Se.width<Ce.width||Se.height<Ce.height,Te=!w.plain||x!==void 0,Ee=w.tools&&!we,B=Ee?ce:null,et=!!w.line&&!we,V=Ee&&P?yR.legend:et?yR.line:0,H=J.useMemo(()=>({left:B?272:8,right:we?8:52,top:Te?42:8,bottom:Math.max(V,8)}),[B,we,Te,V]),tt=J.useRef(Se);J.useLayoutEffect(()=>{O&&Se.width&&Se.height&&(function(e,t,n,r,i){let a=lP(e);e.camera.resize(t,n),e.camera.padding=e.camera.homePadding=r,a&&pP(e,i)}(O,Se.width,Se.height,H,tt.current===Se?.35:0),tt.current=Se)},[O,Se,H]);let[nt,{height:rt}]=oe(),it=V?rt:0;J.useLayoutEffect(()=>{O&&function(e,t){e.camera.padding.bottom!==t&&(e.camera.padding={...e.camera.padding,bottom:t},e.invalidate())}(O,Math.max(it,8))},[O,Se,H,it]);let at=J.useRef(ue);at.current=ue,J.useLayoutEffect(()=>{let e=be.current;if(O&&e)return function(e,t,n){if(e.attach(t),nP)return;nP=!0;let r=tP??n;if(tP=null,!r)return pP(e,0);e.camera.jump(r),e.invalidate()}(O,e,at.current),()=>function(e,t){e.canvas.parentElement===t&&e.detach()}(O,e)},[O]),J.useLayoutEffect(()=>O&&w.flat?function(e){let t=sP(e),n=(t,n)=>{let r=dP(e);uP=t,r&&pP(e,0,n)};return n(0,0),()=>n(38,t?0:38)}(O):void 0,[O,w.flat]);let ot=J.useCallback(()=>{O&&pP(O)},[O]),st=J.useRef(!0);J.useLayoutEffect(()=>{O&&gP(O,c?.map(({lon:e,lat:t})=>q(e,t))??null,st.current?0:.6),st.current=!O},[O,c]),J.useEffect(()=>O?()=>gP(O,null,0):void 0,[O]);let{shown:ct,pointer:lt,point:ut}=function(e,t,n){let[r,i]=J.useState(null),a=J.useRef(null),o=J.useRef(0);return J.useEffect(()=>{let r=t.current;if(!e||!r)return;let s=null,c=null,l=!1,u=()=>{clearTimeout(o.current),l=!1,i(e=>e&&!e.byList?null:e)},d=()=>{clearTimeout(o.current);let e=s;if(!e)return;let t=e.kind===`region`?n?nR:tR:eR;o.current=window.setTimeout(()=>{l=!0,c=a.current,i({hit:e,byList:!1})},t)},f=e.on(`hover`,e=>{if(s=e,!e)return u();if(l&&(e.kind===`area`||e.kind===`region`&&n))return i({hit:e,byList:!1});u(),d()}),p=e=>{let t=r.getBoundingClientRect(),i=[e.clientX-t.left,e.clientY-t.top];if(a.current=i,!(s?.kind!==`region`||n)){if(!l)return d();c&&Math.hypot(i[0]-c[0],i[1]-c[1])>rR&&(u(),d())}};return r.addEventListener(`pointermove`,p),()=>{f(),r.removeEventListener(`pointermove`,p),u()}},[e,t,n]),{shown:r,pointer:a,point:J.useCallback(e=>{clearTimeout(o.current),i(e&&{hit:e,byList:!0})},[])}}(O,R,ve),dt=ct?.byList?ct.hit:null;J.useEffect(()=>O?.on(`hover`,e=>D.getState().hover(e&&(e.kind===`region`||e.kind===`storage`&&nm(e.id))?e.id:null)),[O]),J.useEffect(()=>()=>D.getState().hover(null),[]),J.useEffect(()=>h?O?.on(`hover`,h):void 0,[O,h]),J.useEffect(()=>{k?.set({pointed:dt??S??(ie?{kind:`region`,id:ie}:null)})},[k,dt,S,ie]);let[ft,pt]=J.useState(null),mt=ft?.isPinned?ft.hit:null;J.useEffect(()=>{k?.set({selected:te?{kind:`refinery`,id:te}:ft&&{kind:ft.hit.kind,id:ft.hit.id}})},[k,te,ft]),J.useEffect(()=>{ne||pt(e=>e&&!e.isPinned?null:e)},[ne]),J.useEffect(()=>pt(null),[M]),u(!!mt,()=>pt(null));let ht=J.useRef(0),gt=k?.get(`refineries`)?.refineries;J.useEffect(()=>{let e=te&&gt?.find(e=>e.id===te);if(!O||!e||!Se.width||performance.now()<ht.current)return;let t=window.setTimeout(()=>yP(O,q(e.lon,e.lat)),90);return()=>clearTimeout(t)},[O,te,gt,Se]);let _t=J.useCallback(e=>{if(!O||!k)return;if(ut(null),!e)return pt(null);if(m?.(e)===!0)return;let{kind:t,id:n}=e,r=D.getState();if(t===`refinery`&&gx(n)){let e=function(e,t){let n=vx(e).find(e=>e.id===t);if(!n)return null;let{name:r,members:i}=n,a=i.map(({lon:e,lat:t})=>q(e,t)),o=a.map(e=>e[0]),s=a.map(e=>e[1]),c=[Math.min(...o),Math.min(...s),Math.max(...o),Math.max(...s)],l=i.reduce((e,t)=>e+fo(t.capacity_bcd/1e3)**2,0),u=60;for(let e=0;e<12;e++)u=Math.sqrt(l/.6)*aa(Sx/Math.max(c[2]-c[0]+u,c[3]-c[1]+u))/2;return{id:t,name:r,members:i,box:[c[0]-u,c[1]-u,c[2]+u,c[3]+u]}}(k.get(`refineries`)?.refineries??[],n),{bearing:t,pitch:r}=O.camera.view;return pt(null),e?O.flyTo(O.camera.fit(e.box,{bearing:t,pitch:r})):void 0}if(t===`refinery`)return pt(null),r.selectRefinery(n);if(t===`region`||t===`storage`&&nm(n)){let e=k.get(`measure`)?.regions,i=tL(n),a=t===`region`&&ve&&e&&i&&!e[n]&&e[i];return pt(null),r.selectRegion(a?i:n)}if(t===`alert`&&CR)return r.open(`signals`,{region:k.get(`alerts`)?.find(e=>e.id===n)?.region,params:{tab:`anomalies`,alert:n}});if(t===`flow`){let t=O.card(e)?.ref,i=k.get(`network`)?.edges.find(e=>e.id===n),a=i&&!t?hs(i):null;if(t||a)return t?r.explain(t):r.explainCalculation(a),pt({hit:e,isPinned:!1})}pt({hit:e,isPinned:!0}),yP(O,[e.x,e.y])},[O,k,m,ut,ve]),vt=J.useRef(_t);J.useEffect(()=>{vt.current=_t}),J.useEffect(()=>O?.on(`click`,e=>vt.current(e)),[O]);let yt=(e,t)=>O?.get(e)?.hit(t)??null,bt=(e,t)=>{let n=yt(e,t);n_(I,e)||fe({...I,[e]:!0}),O&&n&&(ut(null),pt({hit:n,isPinned:!0}),yP(O,[n.x,n.y]))},xt=J.useRef(0);J.useEffect(()=>()=>clearInterval(xt.current),[]);let St=({at:e,scale:t=4,box:n,region:r,kind:i,id:a})=>{if(!O)return;clearInterval(xt.current);let{bearing:o,pitch:s}=O.camera.view,c=n&&O.camera.fit(n,{bearing:o,pitch:s}),l=c&&c.scale>xR&&[(n[0]+n[2])/2,(n[1]+n[3])/2],u=l?_P(O,[...l],xR):c??(e&&_P(O,e,t));if(!u)return;if(O.flyTo(u),r)return D.getState().selectRegion(r);if(!i)return;let d=SR[i];if(d&&!n_(I,d)&&fe({...I,[d]:!0}),ht.current=performance.now()+2600,i===`refinery`&&a)return D.getState().selectRefinery(a);let f=40;xt.current=window.setInterval(()=>{let{view:t}=O.camera,n=Math.abs(t.scale/u.scale-1)<.02&&Math.hypot(t.x-u.x,t.y-u.y)*u.scale<6?hr(O.list(),i,e??[t.x,t.y],a):null;n&&vt.current(n),(n||--f<=0)&&clearInterval(xt.current)},400)},Ct=ms(e=>e.place),U=J.useRef(St);J.useEffect(()=>{U.current=St}),J.useEffect(()=>{Ct&&e===`full`&&T===`ready`&&Se.width&&(ms.setState({place:null}),U.current(Ct))},[Ct,e,T,Se]);let wt=Cs(e=>e.playing),Tt=Cs(e=>e.week===null?null:Math.floor(e.week)),Et=mF(O,Ee&&T===`ready`,F,A,I,L.network,L.gauges,L.playback,wt?null:L.measure,H),en=e=>e.kind===`region`?nL(e.id,L,Tt,ve,typeof n==`object`?n:null):O?.card(e)??null,tn=ct&&(!mt||ct.hit.id!==mt.id)?en(ct.hit):null,nn=mt&&en(mt),rn=(e,{action:t,ref:n})=>m?e.kind===`area`&&t?`Click: ${b(t)}`:void 0:nm(e.id)?e.id===N&&ne?.kind===`region`?void 0:`Click: figures for ${Tp[e.id].name}`:e.kind===`flow`?n?`Click: where this figure comes from`:`Click: the parts of this figure`:t?`Click: ${b(t)}`:`Click: keep these facts open`,an=J.useMemo(()=>{let e={},t=new Set(Et.map(e=>e.hit.layer)),n=L.gaps[0];L.impact||(e.scenario=L.resting||pe?`It starts from the latest data, so the past has none.`:`None is active.`),L.storms&&!L.storms.length&&(e.storms=`None in this season up to the date on screen.`),L.missing&&(e.measure=L.missing.why),L.hubs&&!L.hubs.hubs.length?e.hubs=`No hub is known for this product.`:L.hubs&&!L.hubs.period&&(e.hubs=L.hubs.missing?.text??`EIA publishes no spot price for this product.`),!L.network&&n&&(e.flows=e.trade=e.tankers=n),!L.gauges&&n&&(e.storage=n),pe?e.events=e.alerts=e.weather=`This screen tells its own events.`:(ye.isLive?ye.weather&&!ye.weather.marks.length&&(e.weather=ye.weather.available?`No alert is in effect.`:ye.weather.reason??`The service does not answer.`):e.weather=`Alerts are live, so a past date has none.`,ye.events&&!ye.events.events.some(fm)&&(e.events=ye.events.events.length?`None of them has a place on this map.`:`The library has none for these days.`),ye.alerts&&!ye.alerts.some(e=>e.product===M&&nm(e.region))&&(e.alerts=`No region has one for this product.`));let r=!!O&&O.camera.view.scale<1;if(Et.length)for(let n of[`waterways`,`pipelines`,`basins`,`platforms`,`ports`,`terminals`,`rail`,`biofuels`,`refineries`])t.has(n)||(e[n]=r?`zoom in`:`none here`);return e},[O,Et,L.impact,L.resting,L.storms,L.hubs,L.missing?.why,L.network,L.gauges,L.gaps,ye.isLive,ye.events,ye.weather,ye.alerts,M,pe]),on=J.useMemo(()=>{let{playback:e}=L,t=pe&&e&&Tt!==null?{flows:e.months[e.month_of_week[Tt]??-1],stocks:e.dates[Tt]}:null,n=pe?t?.flows:L.network?.period,r=pe?t?.stocks:L.gauges?.period,i=n&&C(n),a=r&&p(r),o={};return i&&(o.flows=o.trade=i),a&&(o.storage=a),L.measure?.period&&(o.measure=y(L.measure.period,Tm[L.measure.id].freq)),L.hubs?.period&&(o.hubs=p(L.hubs.period)),ye.events&&(o.events=p(ye.events.end)),ye.weather&&(o.weather=`live`),ye.alerts?.[0]&&(o.alerts=p(ye.alerts[0].at)),o},[pe,Tt,L.playback,L.network,L.gauges,L.measure,L.hubs,ye.events,ye.weather,ye.alerts]),sn=e=>dI.setState({panel:ce===e?null:e});i(`l`,ce===`layers`?`Close the layers of the map`:`Choose the layers of the map`,()=>sn(`layers`),Ee);let cn=!Ee&&!w.own&&f.some(e=>e.id===`map`);return T===`none`||T===`lost`||T===`failed`?Q.jsx(`section`,{className:pR.stage,style:{height:t},"aria-label":`Map`,children:Q.jsxs(SI,{status:T,hasFigures:!w.plain&&w.layers?.storage!==!1,children:[x,v]})}):Q.jsxs(`section`,{className:pR.stage,style:{height:t,"--foot":`${it}px`},"aria-label":`Map`,"aria-busy":T===`loading`||!A||void 0,children:[Q.jsxs(`div`,{ref:z,className:pR.frame,children:[Q.jsxs(`div`,{className:pR.top,children:[!w.plain&&Q.jsx(mI,{mode:F,onChange:le,compact:we||Se.width<900}),Ee&&Q.jsxs(`div`,{className:pR.toggles,children:[Q.jsx(`button`,{type:`button`,"aria-expanded":ce===`layers`,"data-tip":`Choose what the map shows (L)`,onClick:()=>sn(`layers`),children:`Layers`}),Q.jsx(`button`,{type:`button`,"aria-expanded":ce===`list`,"data-tip":`Everything in view, as a list`,onClick:()=>sn(`list`),children:`In view`}),Q.jsx(`button`,{type:`button`,"aria-expanded":ce===`watch`,"data-tip":`The figures you follow`,onClick:()=>sn(`watch`),children:`Watchlist`})]}),O&&B&&Q.jsx(`aside`,{className:pR.panel,"aria-label":B===`layers`?`Layers`:B===`watch`?`Watchlist`:`In view`,children:B===`watch`?Q.jsx(fR,{}):B===`layers`?Q.jsx(CF,{mode:F,measure:L.measure?.id??null,switches:I,isChanged:de,onSwitch:fe,empty:an,dates:on}):Q.jsx(hF,{engine:O,list:Et,measure:ve?L.measure:null,onPoint:ut,onPick:_t})}),Ee&&ve&&n===void 0&&Q.jsx(`div`,{className:pR.measure,children:Q.jsx(cI,{value:_e,product:M,regions:L.regions,more:L.more,only:me,onChange:ge})}),Q.jsx(`span`,{className:pR.space}),Ee&&Q.jsx(wI,{plants:k?.get(`refineries`)??null,onGo:St}),cn&&!w.tools&&!w.plain&&(!Se.width||Se.width>=vR)&&Q.jsx(`div`,{className:pR.toggles,children:Q.jsx(`button`,{type:`button`,onClick:()=>D.getState().open(`map`),children:`Open the map`})}),x]}),Q.jsx(`div`,{ref:be,className:pR.picture}),T===`loading`&&Q.jsx(`p`,{className:pR.loading,role:`status`,children:`Loading the map`}),O&&!we&&Q.jsx(`div`,{className:pR.right,style:Te?void 0:{top:8},children:Q.jsx(lR,{engine:O,onHome:ot,keys:!0,isStatic:w.plain})}),Q.jsxs(`div`,{className:pR.bottom,children:[Q.jsx(CI,{troubles:[...L.troubles,...ye.troubles],isSlow:j&&F===`hex`,onTerminal:()=>le(`terminal`)}),O&&Ee&&(P?Q.jsx(aI,{ref:nt,engine:O,mode:F,data:L,list:Et,switches:I,isNarrow:Se.width<bR,onClose:()=>dI.setState({legend:!1}),children:Q.jsx(aL,{})}):Q.jsxs(`div`,{className:pR.corner,children:[Q.jsx(ae,{quiet:!0,small:!0,onClick:()=>dI.setState({legend:!0}),children:`Legend`}),Q.jsx(aL,{})]})),O&&et&&Q.jsx(tF,{ref:nt,mode:F,now:ye,data:L,switches:I,onSwitch:fe,hitOf:yt,onPoint:ut,onPick:bt})]}),O&&mt&&nn&&Q.jsx(CL,{engine:O,hit:mt,isSolid:F===`hex`,card:nn,onClose:()=>pt(null),children:(nn.ref||nn.link)&&Q.jsxs(`div`,{children:[nn.ref&&Q.jsx(re,{onClick:()=>D.getState().explain(nn.ref),children:`Where this figure comes from`}),nn.link&&Q.jsx(`a`,{href:nn.link.url,target:`_blank`,rel:`noreferrer`,children:nn.link.name})]})}),O&&ct&&tn&&Q.jsx(SL,{engine:O,hit:ct.hit,isSolid:F===`hex`,card:tn,hint:ct.byList?void 0:rn(ct.hit,tn),pointer:ct.byList?null:lt})]}),w.time&&!we&&Q.jsx(lL,{data:L.playback,regions:L.regions,gap:L.playback?void 0:L.gaps[0],children:v})]})}export{Cs as i,Ts as n,Es as r,wR as t};