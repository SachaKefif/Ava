"""A small offscreen OpenGL surface. Qt composites its premultiplied pixels onto Windows."""

from PySide6.QtGui import QOffscreenSurface, QOpenGLContext, QSurfaceFormat
from PySide6.QtOpenGL import (
    QOpenGLFramebufferObject,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLVertexArrayObject,
)

VERTEX = """#version 330 core
void main(){
    vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
    gl_Position=vec4(p,0.,1.);
}
"""

FRAGMENT = """#version 330 core
uniform float sizePx;
uniform float time;
uniform float energy;
uniform float hue;
uniform float warmth;
uniform float strength;
out vec4 fragColor;

mat2 rot(float a){
    float c=cos(a), s=sin(a);
    return mat2(c,s,-s,c);
}
float bell(float x,float width){
    float q=x/width;
    return exp(-q*q);
}
vec3 silk(float f){
    return .69+.31*cos(6.28318*(vec3(.31,.10,-.04)+f*vec3(.77,.94,.18)));
}

// A nearly volume-preserving displacement in three slowly rotating frames.
float field(vec3 p){
    float r=length(p);
    p.xy=rot(.36*time+.24*sin(.63*time))*p.xy;
    p.yz=rot(.3*cos(.65*time)+.22)*p.yz;
    float fold=sin(3.2*p.x+.65*time)*sin(2.8*p.y-.47*time)*cos(2.4*p.z+.23*time);
    float drift=cos(3.6*p.z+.82*p.y-.78*time)*sin(2.9*p.x-1.42*p.y+.71*time);
    float tide=cos(4.44*p.y+1.24*p.z+.41*time)*sin(3.72*p.x+1.15*p.z+.8*time);
    return r-1.-strength*(.071*fold+.052*drift+.024*tide)-.022*energy;
}
vec3 normalAt(vec3 p){
    vec2 e=vec2(.0025,0.);
    return normalize(vec3(field(p+e.xyy)-field(p-e.xyy),
                          field(p+e.yxy)-field(p-e.yxy),
                          field(p+e.yyx)-field(p-e.yyx)));
}

// Studio lights reflected in the outer layer. The narrow highlights split into
// spectral edges as the incidence angle changes.
vec3 studio(vec3 r){
    r.xy=rot(-.34+.22*sin(.37*time))*r.xy;
    float strip=r.y-.71-.15*r.x;
    vec3 pearl=vec3(.92,.97,1.);
    vec3 c=pearl*(.6*bell(strip,.032)+.19*bell(strip,.14))*smoothstep(-.2,.25,r.z)*(1.-smoothstep(-.4,.65,r.x));
    c+=vec3(.68,.85,1.)*.36*bell(r.x+.86,.073)*smoothstep(-.48,.35,r.y);
    c+=pearl*.92*pow(max(0.,dot(r,normalize(vec3(-.57,.54,.67)))),96.);
    c+=pearl*.45*bell(strip-.054,.009)*smoothstep(.15,.55,r.z)*bell(r.x+.46,.41);
    c+=vec3(.66,.7,1.)*.62*bell(r.x-.75,.044)*smoothstep(-.5,.4,r.y)*smoothstep(.0,.45,-r.z);
    c+=vec3(.7,.47,1.)*.57*bell(r.y+.91,.046)*smoothstep(-.3,.4,r.x);
    return c;
}

// A stack of translucent nacreous folds seen through a refracting interface.
vec3 fluid(vec3 p,vec3 ray, float thickness, vec3 base){
    vec3 c=base;
    float t=time;
    for(int k=0;k<6;k++){
        float i=float(k)/5.;
        vec3 q=p+ray*(.16+1.42*(1.-i))*thickness;
        q.xy=rot(.43+.28*sin(.52*t)+.64*(i-.5))*q.xy;
        q.xz=rot(.42*sin(.61*t)+.24)*q.xz;
        float a=q.x+.15*sin(3.6*q.y+q.z+t*.7);
        float b=q.y+.20*cos(3.25*a-.8*t+2.6*i)+.14*sin(2.6*q.z+.71*t-1.6*a);
        float d=b-.36*sin(2.56*a+1.18*i+.51*t)-.19*cos(2.2*a-.41*t+q.z)-.86*(i-.5);
        float f=sin(3.6*a+2.7*i+.87*t)+.52*cos(3.*b-1.3*q.z-.63*t);
        float broad=bell(d,.28);
        float sheen=bell(d,.052+.08*(1.-i));
        float lace=bell(d-.025,.009+.003*abs(f));
        float streak=bell(d+.072,.0055);
        float phase=.5+.5*sin(2.3*a+q.z+.69*t+5.*i+hue);
        vec3 dye=mix(vec3(.23,.36,.95),vec3(.66,.37,.98),phase);
        dye=mix(dye,vec3(.26,.87,1.),smoothstep(.05,1.4,f));
        float light=.48+.51*cos(3.25*a-3.1*i+.67*t);
        c=mix(c,dye,.24*broad);
        c+=dye*(.035+.13*light)*broad;
        c+=silk(phase*.75+.23*f)*((.04+.18*light)*sheen+(.02+.14*light)*lace+.04*streak);
    }
    return c;
}
// Light gathers along two curling membranes at different depths.
vec3 veil(vec2 u,float t,float depth){
    u=rot(-.34+.32*sin(t*.4)+depth*.46)*u;
    float x=u.x+.14*sin(3.2*u.y+.8*t+depth);
    float y=u.y+.23*sin(2.9*x+.85*t-.7*depth)+.15*cos(3.7*x-.67*t+1.6*depth);
    float m=.54*cos(2.9*x-.88*t+depth*1.6);
    float d=y+.25*m+.1*depth-.11*sin(t*.8-depth);
    float width=.08+.2*(.5+.5*sin(3.6*x-.73*t+depth));
    float f=d/width;
    float v=.5+.5*cos(3.4*x-.62*t+depth*2.7+.82*f);
    vec3 glass=mix(vec3(.39,.17,.98),vec3(.035,.67,1.),v);
    vec3 trim=mix(vec3(1.,.59,.88),vec3(.52,1.,1.),v);
    vec3 c=glass*(.81*bell(f,.86)+.32*bell(f-.42,1.8));
    c+=trim*(.57*bell(f+.47,.22)+.38*bell(f+.63,.062));
    c+=trim*(.22*bell(f+.95,.048)+.095*bell(f+1.19,.03));
    c+=trim*bell(f-.53,.06)*.15;
    return c*(.62+.37*sin(x*3.1+t*.82-depth))*(1.-smoothstep(.35,1.2,length(u)));
}
void main(){
    vec2 uv=2.55*(gl_FragCoord.xy/sizePx-.5);
    float rr=length(uv);
    if(rr>1.22){fragColor=vec4(0.);return;}
    // Conservative sphere tracing. Track the nearest distance for silhouette AA.
    vec3 eye=vec3(uv,1.42);
    vec3 view=vec3(0.,0.,1.);
    vec3 p=eye;
    float closest=2.;
    float eps=1.28/sizePx;
    for(int j=0;j<36;j++){
        float dist=field(p);
        closest=min(closest,dist);
        if(dist<.00028 || p.z<-.38 || dist>closest+.05) break;
        p.z-=dist*.80;
    }
    float mask=1.-smoothstep(.00028,.00028+eps*1.75,closest);
    if(mask<.001){fragColor=vec4(0.);return;}
    vec3 n=normalAt(p);
    float facing=clamp(dot(view,n),0.,1.);
    vec3 ray=refract(-view,n,1./1.39);
    float lengthInGlass=max(.28,-dot(p,ray));
    vec3 interior=p+ray*(1.73*lengthInGlass);
    vec3 refl=reflect(-view,n);
    float edge=pow(1.-facing,2.4);
    vec3 ice=vec3(.48,.84,1.);
    vec3 iris=vec3(.69,.51,1.);
    float tilt=.5+.5*cos(.53*time+3.1*interior.x+1.5*interior.z+hue);
    vec3 tint=mix(ice,iris,tilt);
    vec3 c=vec3(.022,.028,.125)+.09*tint*(.64+.36*interior.y);
    c+=.35*ice*bell(length(interior.xy-vec2(-.34,-.32)),.36);
    c+=.12*iris*bell(length(interior.xy-vec2(.35,.25)),.42);
    c=fluid(p,ray,lengthInGlass,c);
    c+=veil(.76*uv+.47*interior.xy,time,1.3);
    c+=veil(.88*uv+.35*ray.xy,time,-1.1);
    float angle=atan(n.y,n.x);
    float spectral=1.7*facing+.07*sin(5.*angle+time)+.15*sin(3.*n.x-time);
    vec3 film=silk(spectral);
    c+=film*(.025+.15*energy)*bell(length(uv+.22*n.xy),.86);
    // Compression keeps rich reflected color in the brighter crests.
    c=1.-exp(-1.28*c);
    c=mix(c,.015+.21*tint,.77*bell(facing-.39,.12));
    c+=.45*film*bell(facing-.28,.068);
    c+=.22*film*bell(facing-.54,.032)*(.55+.45*sin(angle*4.+time));
    float arc=pow(.5+.5*cos(angle*3.+.68*time),2.);
    c+=arc*film*bell(facing-.326,.017)*.38;
    c+=arc*vec3(.62,.85,1.)*bell(facing-.49,.012)*.49;
    c+=.16*ice*bell(facing-.61,.024)*pow(.5+.5*sin(angle*3.-.81*time),3.);
    c+=studio(refl);
    c+=tint*(.10+.22*energy)*pow(max(0.,dot(n,normalize(vec3(-.4,.75,.7)))),4.);
    c+=edge*(.44*film+.29*tint);
    c+=vec3(.68,.85,1.)*bell(facing,.145);
    c=mix(vec3(dot(c,vec3(.26,.56,.18))),c,1.13);
    c=mix(c,vec3(c.b,c.r*.62,c.g*.79),warmth);
    float alpha=mask*clamp(.65+.31*dot(c,vec3(.23,.53,.24))+.22*edge,.65,1.);
    fragColor=vec4(clamp(c,0.,1.)*alpha,alpha);
}
"""


class Glass:
    def __init__(self):
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.CoreProfile)
        fmt.setAlphaBufferSize(8)
        self.ctx = QOpenGLContext()
        self.ctx.setFormat(fmt)
        if not self.ctx.create():
            raise RuntimeError("OpenGL 3.3 indisponible")
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.ctx.format())
        self.surface.create()
        self.current()
        try:
            self.gl = self.ctx.functions()
            self.device = self.gl.glGetString(0x1F01)
            self.program = QOpenGLShaderProgram()
            for stage, source in ((QOpenGLShader.Vertex, VERTEX), (QOpenGLShader.Fragment, FRAGMENT)):
                if not self.program.addShaderFromSourceCode(stage, source):
                    raise RuntimeError(self.program.log())
            if not self.program.link():
                raise RuntimeError(self.program.log())
            self.vao = QOpenGLVertexArrayObject()
            self.vao.create()
            self.fbo = None
        finally:
            self.ctx.doneCurrent()

    def current(self):
        if not self.ctx.makeCurrent(self.surface):
            raise RuntimeError("Contexte OpenGL perdu")

    def render(self, size, t, energy=0.15, hue=0.0, warmth=0.0, strength=1.0):
        self.current()
        try:
            if self.fbo is None or self.fbo.width() != size:
                self.fbo = QOpenGLFramebufferObject(size, size)
            if not self.fbo.bind() or not self.program.bind():
                raise RuntimeError("Surface OpenGL indisponible")
            self.gl.glViewport(0, 0, size, size)
            self.vao.bind()
            for key, x in (
                ("sizePx", size),
                ("time", t),
                ("energy", energy),
                ("hue", hue),
                ("warmth", warmth),
                ("strength", strength),
            ):
                self.gl.glUniform1f(self.program.uniformLocation(key), float(x))
            self.gl.glDrawArrays(0x0004, 0, 3)
            self.vao.release()
            self.program.release()
            image = self.fbo.toImage()
            self.fbo.release()
            return image
        finally:
            self.ctx.doneCurrent()

    def close(self):
        if self.ctx.makeCurrent(self.surface):
            self.fbo = None
            self.vao.destroy()
            self.program = None
            self.ctx.doneCurrent()
        self.surface.destroy()
