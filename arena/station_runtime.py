"""Small compatibility layer for the generated station rules (Python stdlib)."""
import ast
import math
import re
import secrets
from pathlib import Path
from typing import NamedTuple

PI, TAU, INF = math.pi, math.tau, math.inf
cos, deg_to_rad, is_finite, is_inf = math.cos, math.radians, math.isfinite, math.isinf
absf, floori, ceili = abs, math.floor, math.ceil
maxi = maxf = max
mini = minf = min
String = str


def clampf(x, lo, hi):
    return min(hi, max(x, lo))


clampi = clampf


def is_kind(x, cls):
    return type(x) is cls


def is_same(a,b):
    return a is b


def unicode_at(s,i):
    return ord(s[i])


def indices(a):
    return range(a) if isinstance(a,int) else a


def has(a,b):
    return b in a


def empty(x):
    return not x


def length(x):
    return len(x) if isinstance(x,str) else x.length()


def roundi(x):
    return math.floor(x+.5) if x>=0 else math.ceil(x-.5)


def posmod(a,b):
    return a % b


def station_hash(seed,area):
    return hash((seed,area))


def outside_box(rect,a,b):
    x,y=rect.position
    return (a.x<x and b.x<x or a.y<y and b.y<y or
            a.x>x+rect.size.x and b.x>x+rect.size.x or
            a.y>y+rect.size.y and b.y>y+rect.size.y)


def is_equal_approx(a,b):
    return math.isclose(a,b,abs_tol=1e-5,rel_tol=1e-5)


def is_zero_approx(x):
    return abs(x)<1e-5


def signf(x):
    return (x>0)-(x<0)


def lerpf(a,b,t):
    return a+(b-a)*t


def smoothstep(a,b,x):
    t=clampf((x-a)/(b-a),0,1)
    return t*t*(3-2*t)


class D(dict):
    __slots__=()
    __getattr__=dict.__getitem__
    __setattr__=dict.__setitem__

    def erase(self,k):
        self.pop(k,None)

    def keys(self):
        return A(super().keys())

    def values(self):
        return A(super().values())

    def duplicate(self,deep=False):
        return clone(self) if deep else D(self)

    def merge(self,other,overwrite=False):
        for k in other:
            if overwrite or k not in self:
                self[k]=other[k]

    def make_read_only(self):
        pass


class A(list):
    def duplicate(self,deep=False):
        return clone(self) if deep else A(self)

    def erase(self,x):
        if x in self:
            self.remove(x)

    def assign(self,v):
        self[:]=v

    def resize(self,n):
        del self[n:]
        self.extend([0]*(n-len(self)))

    def fill(self,v):
        self[:]=[v]*len(self)

    def find_custom(self,fn):
        return next((i for i,x in enumerate(self) if fn(x)),-1)

    def filter(self,fn):
        return A(filter(fn,self))

    def any(self,fn):
        return any(map(fn,self))

    def slice(self,a,b=None):
        return A(self[a:b])

    def pop_front(self):
        return self.pop(0)

    append_array=list.extend
    find=list.index
    pop_at=pop_back=list.pop


def clone(x):
    if isinstance(x,dict):
        return D((k,clone(x[k])) for k in x)
    if isinstance(x,list):
        return A(map(clone,x))
    return x


Dictionary = D
PackedVector2Array = PackedFloat64Array = PackedByteArray = PackedInt32Array = A


class Vector2(NamedTuple):
    x: float
    y: float

    def __add__(self,v):
        return Vector2(self.x+v.x,self.y+v.y)

    def __sub__(self,v):
        return Vector2(self.x-v.x,self.y-v.y)

    def __mul__(self,f):
        if isinstance(f,Vector2):
            return Vector2(self.x*f.x,self.y*f.y)
        return Vector2(self.x*f,self.y*f)

    __rmul__=__mul__

    def __truediv__(self,f):
        return self*(1/f)

    def __neg__(self):
        return self*(-1)

    def dot(self,v):
        return self.x*v.x+self.y*v.y

    def length_squared(self):
        return self.dot(self)

    def length(self):
        return math.hypot(*self)

    def distance_squared_to(self,v):
        x=self.x-v.x
        y=self.y-v.y
        return x*x+y*y

    def distance_to(self,v):
        return math.hypot(self.x-v.x,self.y-v.y)

    def direction_to(self,v):
        return (v-self).normalized()

    def normalized(self):
        return self/(self.length() or 1)

    def limit_length(self):
        return self/max(1,self.length())

    def is_finite(self):
        return is_finite(self.x) and is_finite(self.y)

    def is_zero_approx(self):
        return max(abs(self.x),abs(self.y))<1e-5

    def is_equal_approx(self,v):
        return (self-v).is_zero_approx()

    def ceil(self):
        return Vector2(math.ceil(self.x),math.ceil(self.y))

    def round(self):
        return Vector2(roundi(self.x),roundi(self.y))

    def max(self,v):
        return Vector2(max(self.x,v.x),max(self.y,v.y))

    def min(self,v):
        return Vector2(min(self.x,v.x),min(self.y,v.y))

    def floor(self):
        return Vector2(math.floor(self.x),math.floor(self.y))

    def rotated(self,a):
        c,s=math.cos(a),math.sin(a)
        return Vector2(self.x*c-self.y*s,self.x*s+self.y*c)

    def lerp(self,v,t):
        return self+(v-self)*t


Vector2.ZERO=Vector2(0,0)
Vector2.ONE=Vector2(1,1)
Vector2.RIGHT=Vector2(1,0)
Vector2i=Vector2


class Rect2(NamedTuple):
    position: Vector2
    size: Vector2

    @property
    def end(self):
        return self.position+self.size

    def get_area(self):
        return self.size.x*self.size.y

    def has_area(self):
        return min(self.size)>0

    def is_finite(self):
        return self.position.is_finite() and self.size.is_finite()

    def encloses(self,r):
        return min(r.position-self.position)>=-1e-5 and min(self.end-r.end)>=-1e-5

    def grow(self,t):
        return Rect2(self.position-Vector2(t,t),self.size+Vector2(2*t,2*t))

    def has_point(self,p):
        x,y=self.position
        return x<=p.x<x+self.size.x and y<=p.y<y+self.size.y

    def get_center(self):
        return self.position+self.size*.5

    def intersects(self,b,border=False):
        x=min(self.end.x,b.end.x)-max(self.position.x,b.position.x)
        y=min(self.end.y,b.end.y)-max(self.position.y,b.position.y)
        return min(x,y)>=0 if border else min(x,y)>0


class RandomNumberGenerator:
    """PCG32 sequence used for station placement."""
    @property
    def seed(self):
        return self._seed

    @seed.setter
    def seed(self,v):
        self._seed=v
        self.state=0
        self.randi()
        self.state=(self.state+v) & ((1<<64)-1)
        self.randi()

    def randomize(self):
        self.seed=secrets.randbits(50)

    def randi(self):
        old=self.state
        self.state=(old*6364136223846793005+2885390081777926815)&((1<<64)-1)
        x=(((old>>18)^old)>>27)&0xffffffff
        r=old>>59
        return ((x>>r)|(x<<((-r)&31)))&0xffffffff

    def randi_range(self,a,b):
        if a==b:
            return a
        n=b-a+1
        while True:
            x=self.randi()
            if x >= (1<<32)%n:
                return a+x%n

    def randf(self):
        e=self.randi()
        return math.ldexp(self.randi()|0x80000001,e.bit_length()-64) if e else 0

    def randf_range(self,a,b):
        return a+(b-a)*self.randf()


def maps(cls):
    """Load the three shipped text resources directly, without an editor cache."""
    base=Path(__file__).resolve().parents[1]/"game"/"world"
    for name in ("station_inner","station_map","station_outer"):
        data=cls()
        source=(base/(name+".tres")).read_text("utf8")
        for key,raw in re.findall(r"^(\w+) = (.*?)(?=^\w+ = |\Z)",source,re.M|re.S):
            raw=raw.strip()
            if key=="script":
                continue
            if "Rect2(" in raw:
                rects=A()
                for coords in re.findall(r"Rect2\(([^)]+)\)",raw):
                    x,y,w,h=map(float,coords.split(","))
                    rects.append(Rect2(Vector2(x,y),Vector2(w,h)))
                value=rects[0] if key=="bounds" else rects
            elif raw.startswith("Packed"):
                nums=ast.literal_eval("["+raw.split("(",1)[1][:-1]+"]")
                value=A(Vector2(x,y) for x,y in zip(nums[::2],nums[1::2])) if "Vector2" in raw else A(nums)
            elif raw.startswith("Array"):
                value=A(ast.literal_eval(raw.split("(",1)[1][:-1]))
            elif raw=="true":
                value=True
            else:
                value=ast.literal_eval(raw)
            setattr(data,key,value)
        yield data
