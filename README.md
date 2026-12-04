# planimeter 极式面积仪 · 屏幕上的交互仿真模拟器

用屏幕上虚拟的两根杆和一个测轮仿真一个[极式测面仪](https://en.wikipedia.org/wiki/Planimeter)。

Planimeter 是一个纯机械结构的尺子一样的东西。

![Planimeter如图所示，在中国的话，这东西实际上大概率都是清朝时候进口的洋玩意了](pic1.jpg)

他最神奇的一点是，只需要将其放置好，然后让他的笔尖划过你要测量面积的一个区域的边界（区域可以是任意的闭合曲线，不规则的或者有洞的、空心的），就可以神奇的通过轮盘上面的刻度知道这个任意曲线内包络的面积是多少。他是纯简单机械结构，靠轮盘和桌子的摩擦力工作，除了两个杆子，以及一个轮子，没有任何其他复杂的齿轮或者连杆机构了。

这里有一个视频演示了原理：

[【怎样用2根棍子测量图形的面积？揭秘构思巧妙的求面积神器】](https://www.bilibili.com/video/BV1i94y1G7cy)

我做了这个程序，以在你的电脑显示器（电脑桌面也是桌面）上面，仿真出来一个这样的机构，在屏幕上用光标拖动描迹针绕任意闭合图形一圈，机械机构实时运动，测轮累计滚动，最后同时给出几何面积与仪器读数换算面积，并比较误差。

这个程序原理上，仿真只计算那个轮盘移动的平行分量滚动的像素距离，然后计算出来包络的面积的大小，与真实像素面积相比，然后计算两者的误差。

这个程序，作为一个原理演示的模拟器，以及电脑玩具还是挺有意思的。可能适合前端仔在一些场景下不是很精确的测量一些东西的面积……很有意思。想想当你的同事看见你拿着这个神奇的东西在测量面积，会觉得你可能是一个18xx年的古代人吧。

## 工作原理

> [!WARNING]
> 我放弃修复公式了，GitHub的公式支持就是一坨屎，根本没法看，修复了半天，公式都看着成唐氏了还是有一大堆公式没法渲染...有条件的我建议还是找个渲染器看看[这个版本吧：README_2.md](README_2.md)，或者[从知乎上面看](https://zhuanlan.zhihu.com/p/2112331187867984106)。这个版本的Markdown无法被GitHub很好的在线渲染，但是在本地找个比较好的Markdown渲染器是看着效果最好的。

机构由极点 `P`、肘关节 `E`、描迹针 `T` 组成，满足 `|E-P| = R`、`|T-E| = L`。给定鼠标位置 `T`，肘关节由两圆交点求出，并沿用上一帧的分支以保持运动连续。

下图就是本程序的仿真面积仪的示意图，图中，橙色杆子是线段PE也就是极点到肘关节，蓝色是线段ET也就是肘关节到描迹针。黄色圆是转轮（对应于实际面积仪上面的带刻度转轮，程序里面不好仿真摩擦转动的效果，但是我给出了这个转轮理论上获得的滚动长度），洋红色瞄准器一样的就是描迹针。

![本程序的机构如下图所示](assets/planimeter_preview.png)

测轮轮轴平行于描迹臂，因此只记录垂直于杆的运动分量：

$$
ds = dW \cdot \mathbf{n}, \qquad \mathbf{n} = \frac{(T-E)^{\perp}}{|T-E|}
$$

反过来，沿杆方向的分量只让测轮打滑，不进入读数。程序中，把测轮位移拆成两条路径并叠加显示，

![程序工作的截图](assets/overlay_live.png)

程序内的含义是：

| 图形 | 含义 |
| --- | --- |
| 金色实线 | `Δs` 滚动分量路径，真正参与计数 |
| 灰色虚线 | 沿杆滑移分量路径，不参与计数 |
| 暗金色虚线 | 测轮接触点的实际运动轨迹 |

当前测轮处用虚线连成平行四边形，表示“实际位移 = 滚动分量 + 滑移分量”。按 `W` 可开关这组显示。

测轮旁还有一条带刻度的金色标尺，长度对应当前净读数 `Δs`；它始终垂直于描迹臂，因此会跟着杆子一起转动。拖动过程中测轮可能短暂反转，所以金色路径的**总长度**不一定等于净读数，净读数看标尺或 HUD 里的 `Δs`。

沿闭合边界积分得到：

$$
A = L s + k \pi r^2, \qquad r^2 = R^2 + L^2 - 2Lw
$$

其中 `s` 为测轮滚过弧长，`k` 为描迹针绕极点的圈数（极点在图形外时为 0），`w` 为测轮到肘关节的距离。程序取 `w = L/2`，此时零圆半径 `r = R`，修正项就是 `k·πR²`。

几何面积由格林公式 / 鞋带公式从同一条闭合轨迹独立计算，用于和测轮读数对照。

上面的这个核心公式其中 $A$ 是描迹针闭合曲线所围的带符号面积，$s$ 是测轮滚过的带符号弧长，$k$ 是描迹针绕极点的圈数，$R,L,w$ 分别是极臂长、描迹臂长和测轮到肘关节的距离。

我们现在开始证明，为什么这个简单的机械机构能测量面积。下面的证明只使用标准的向量微积分与绕数（winding number），并在最后说明数值实现、退化情形和与代码的对应关系。

证明思路：

1. 把测轮位移分解为沿杆滑移 $dl=dW\cdot u$ 和垂直杆滚动 $ds=dW\cdot n$；
2. 用 $T=E+Lu$ 展开 $\frac12T\times dT$，得到 $A=Ls+\pi R^{2}k_{\phi}+\pi(L^{2}-2Lw)k_{\theta}$；
3. 证明极臂绕数 $k_{\phi}$ 与描迹臂绕数 $k_{\theta}$ 相等（两臂夹角是三角形内角，闭合后净变化为零），于是合并为 $\pi r^{2}k$。

在标准欧氏平面 $\mathbb{R}^{2}$ 中工作，使用标准定向。对向量 $ a=(a_{x},a_{y}) $、 $ b=(b_{x},b_{y}) $ ，记二维叉积

$$
a\times b = a_{x}b_{y}-a_{y}b_{x}.
$$

它满足 $a\times b=-b\times a$。若 $a$ 逆时针旋转 $90^{\circ}$ 得到 $a^{\perp}=(-a_{y},a_{x})$，则

$$
a\times b = a\cdot b^{\perp}.
$$

机构由以下点和长度组成：

| 符号 | 含义 |
| --- | --- |
| $P$ | 极点，固定不动 |
| $E$ | 肘关节 |
| $T$ | 描迹针 |
| $W$ | 测轮与纸面的接触点 |
| $R$ | 极臂长，$\vert E-P\vert=R$ |
| $L$ | 描迹臂长，$\vert T-E\vert=L$ |
| $w$ | 测轮沿描迹臂到肘关节的距离，$0<w<L$ |

记

$$
u=\frac{T-E}{L},\qquad n=u^{\perp},
$$

于是 $|u|=1$，$n$ 是描迹臂的单位法向，且 $u\times n=1$。测轮位置为

$$
W=E+w u.
$$

令 $\phi$ 是 $E-P$ 的方向角，$\theta$ 是 $u$ 的方向角，令

$$
\alpha=\theta-\phi.
$$

在固定装配分支下，$\alpha$ 是两臂之间的夹角（差一个常数 $\pi$）。

曲线 $\gamma$ 是描迹针走过的闭合分段 $C^{1}$ 曲线。本文所有积分均按逆时针为正面定向；若实际沿顺时针描迹，所有带符号量同时变号，公式不变。

> [!NOTE]
> 为了简化书写，证明中把极点平移到原点 $P=0$。对闭合曲线，面积分 $\frac12\oint T\times dT$ 在平移下不变，因此这不失一般性。

> [!NOTE]
> 程序运行在屏幕坐标系（$y$ 轴向下），其视觉定向与标准数学坐标相反。公式对两种定向都成立，只是 $A$、$s$、$k$ 会同时变号；界面最终显示面积的绝对值。

然后考虑把极点放在原点，写

$$
E=R(\cos\phi,\sin\phi)=R e^{i\phi},
\qquad
u=(\cos\theta,\sin\theta)=e^{i\theta},
$$

则

$$
T=E+L u,
\qquad
W=E+w u.
$$

测轮轮轴平行于 $u$，所以测轮只能在垂直于 $u$ 的方向上滚动。若测轮接触点在时间 $dt$ 内位移 $dW$，则测轮转过的弧长为

$$
ds=dW\cdot n.
$$

沿 $u$ 的分量

$$
dl=dW\cdot u
$$

只会让测轮侧向打滑，不产生转动。这一点是理解整个仪器的关键。

把 $dE$ 分解到 $u,n$ 两个方向。因为 $dE=R d\phi n_{\phi}$，其中 $n_{\phi}=(-\sin\phi,\cos\phi)$，而

$$
n_{\phi}\cdot u=\sin(\theta-\phi)=\sin\alpha,
\qquad
n_{\phi}\cdot n=\cos(\theta-\phi)=\cos\alpha,
$$

所以

$$
dE=R d\phi(\sin\alpha u+\cos\alpha n).
$$

又因为 $|u|=1$，有 $du=d\theta n$，于是

$$
dW=dE+w du
=R\sin\alpha d\phi u
+(R\cos\alpha d\phi+w d\theta)n.
$$

因此

$$
dl=R\sin\alpha d\phi ,
\qquad
ds=R\cos\alpha d\phi+w d\theta .
\qquad\text{(1)}
$$

这就是测轮读数的微分形式：只有 $ds$ 那一项会进入读数。

因此，我们得到：

### 定理：极式测面仪面积公式

设描迹针沿闭合分段 $C^{1}$ 曲线 $\gamma$ 运动，机构在运动过程中不经过退化位形，则

$$
A(\gamma)=L s(\gamma)+\pi r^{2}k(\gamma)
\qquad\text{(2)}
$$

其中

$$
r^{2}=R^{2}+L^{2}-2Lw,
\qquad
s(\gamma)=\oint_{\gamma}ds,
\qquad
k(\gamma)=\frac{1}{2\pi}\oint_{\gamma}d\psi,
$$

而 $\psi$ 是向量 $T-P$ 的连续角度提升，即 $k$ 是描迹针绕极点的带符号圈数。

特别地：

- 极点在图形外且 $\gamma$ 是简单闭曲线时，$k=0$，于是 $A=Ls$。
- 极点在图形内且 $\gamma$ 是简单闭曲线时，$k=\pm1$，于是 $A=Ls\pm\pi r^{2}$。

### 严格证明过程

下面给出**定理：极式测面仪面积公式**的严格证明过程，首先我们证明几个引理：

#### 引理 1：测轮读数的微分形式

由上一节，直接得到

$$
ds=dW\cdot n=R\cos\alpha d\phi+w d\theta.
\qquad\text{(3)}
$$

证毕。

#### 引理 2：面积与测轮读数的分解

面积用带符号的扇形积分表示：

$$
A=\frac12\oint_{\gamma}T\times dT.
\qquad\text{(4)}
$$

由 $T=E+Lu$、$dT=dE+L d\theta n$，得

$$
T\times dT
=(E+Lu)\times(dE+L d\theta n)
=E\times dE
+L d\theta (E\times n)
+L (u\times dE)
+L^{2}d\theta.
\qquad\text{(5)}
$$

逐项计算：

$$
E\times dE=R^{2}d\phi,
\qquad\text{(6)}
$$

$$
E\times n
=R e^{i\phi}\times n
=R\cos(\phi-\theta)
=R\cos\alpha,
\qquad\text{(7)}
$$

$$
u\times dE
=u\times(R d\phi n_{\phi})
=R\cos(\theta-\phi) d\phi
=R\cos\alpha d\phi.
\qquad\text{(8)}
$$

代回 (5)：

$$
T\times dT
=R^{2}d\phi
+LR\cos\alpha (d\theta+d\phi)
+L^{2}d\theta.
\qquad\text{(9)}
$$

另一方面，由 (3)，

$$
L ds=LR\cos\alpha d\phi+Lw d\theta.
\qquad\text{(10)}
$$

用 (9) 减去 (10)：

$$
\frac12 T\times dT-L ds
=\frac12R^{2}d\phi
+\frac12LR\cos\alpha (d\theta-d\phi)
+\frac12(L^{2}-2Lw)d\theta.
\qquad\text{(11)}
$$

注意 $\alpha=\theta-\phi$，所以 $d\theta-d\phi=d\alpha$。沿闭合曲线积分，

$$
\oint_{\gamma}\cos\alpha d\alpha
=\oint_{\gamma}d(\sin\alpha)
=0,
\qquad\text{(12)}
$$

因为 $\sin\alpha$ 是单值周期函数，闭合回路上首尾相同。于是对 (11) 积分得到

$$
A-Ls
=\frac12R^{2}\oint d\phi
+\frac12(L^{2}-2Lw)\oint d\theta.
\qquad\text{(13)}
$$

记

$$
k_{\phi}=\frac{1}{2\pi}\oint d\phi,
\qquad
k_{\theta}=\frac{1}{2\pi}\oint d\theta,
$$

分别为肘关节绕极点的圈数和描迹臂方向绕自身的圈数。则

$$
A=Ls+\pi R^{2}k_{\phi}
+\pi(L^{2}-2Lw)k_{\theta}.
\qquad\text{(14)}
$$

证毕。

#### 引理 3：两个绕数相等

设 $\beta=\angle PET$ 是三角形 $PET$ 在 $E$ 处的内角，$d=|T-P|$。由余弦定理，

$$
\cos\beta=\frac{R^{2}+L^{2}-d^{2}}{2RL}.
\qquad\text{(15)}
$$

描迹针走的是闭合曲线，所以 $d(t)$ 是周期函数；因此 $\beta(t)$ 是连续周期函数，并且取值在 $[0,\pi]$ 内。固定装配分支下，两臂夹角 $\alpha$ 与 $\beta$ 只相差一个常数 $\pi$（取决于定向），所以 $\alpha(t)$ 也是连续周期函数，净变化为零：

$$
\oint d\alpha=0.
\qquad\text{(16)}
$$

但由 $\alpha=\theta-\phi$，有

$$
\oint d\alpha
=\oint d\theta-\oint d\phi
=2\pi(k_{\theta}-k_{\phi}).
\qquad\text{(17)}
$$

结合 (16) 得

$$
k_{\theta}=k_{\phi}=:k.
\qquad\text{(18)}
$$

直观上，肘关节在半径为 $R$ 的圆上运动，而两臂夹角是三角形内角，不可能在闭合过程中“多转一圈”；因此极臂和描迹臂的转角必须同步。

证毕。

### 三个引理合成大定理

把 (18) 代入 (14)：

$$
A
=Ls+\pi R^{2}k+\pi(L^{2}-2Lw)k
=Ls+\pi(R^{2}+L^{2}-2Lw)k
=Ls+\pi r^{2}k.
\qquad\text{(19)}
$$

这正是 (2)，也就是**定理：极式测面仪面积公式**。证毕。

然后：为什么 $k$ 就是描迹针绕极点的圈数？

由

$$
T=R e^{i\phi}+L e^{i\theta}.
\qquad\text{(20)}
$$

若 $R>L$，把第二项连续收缩为零：

$$
T_{t}=R e^{i\phi}+tL e^{i\theta},
\qquad t\in[0,1].
$$

因为 $|R e^{i\phi}|=R>L\ge tL$，所以 $T_{t}$ 始终不为零。绕数在连续形变下不变，因此 $T$ 绕原点的圈数等于 $R e^{i\phi}$ 的圈数，即 $k_{\phi}=k$。若 $L>R$，同理把第一项收缩为零，得到 $k=k_{\theta}=k$。若 $R=L$，在 $T=P$ 处机构奇异；代码取 $R>L$，因此不涉及这一情形。于是 $k$ 就是描迹针绕极点的圈数。

### 其他推论与物理解释

#### 极点在图形外

若 $\gamma$ 是简单闭曲线且极点在其外部，则描迹针绕极点的圈数为零，$k=0$，于是

$$
A=Ls.
\qquad\text{(21)}
$$

这就是常见的“测轮读数乘以描迹臂长”公式。此时 $w$ 完全不出现在结果中：测轮装在描迹臂的哪个位置都一样。

#### 极点在图形内

若极点位于简单闭曲线内部，则 $k=\pm1$，于是

$$
A=Ls\pm\pi r^{2}.
\qquad\text{(22)}
$$

符号由描迹方向决定。这个常数不是经验修正，而是绕数项 $\pi r^{2}k$ 的直接结果。

#### 零圆 / 中性圆

半径 $r=\sqrt{R^{2}+L^{2}-2Lw}$ 的圆称为零圆（neutral circle）或中性圆。取 $\gamma$ 为以极点为中心、半径 $r$ 的圆，逆时针走一圈。此时

$$
A=\pi r^{2},\qquad k=1,
$$

代入 (2) 得

$$
L s=A-\pi r^{2}=0.
\qquad\text{(23)}
$$

也就是说，沿零圆描迹一圈，测轮净读数为零。这正是“零圆”这个名字的来源。

代码取 $w=L/2$，此时

$$
r^{2}=R^{2}+L^{2}-2L\cdot\frac{L}{2}=R^{2},
\qquad
r=R.
\qquad\text{(24)}
$$

所以极点在图形内时的修正项恰好是 $\pi R^{2}$，也就是肘关节绕极点扫出的圆面积。这让程序里的常数有一个很直观的几何解释。

> [!NOTE]
> 若 $r^{2}<0$，即 $w>(R^{2}+L^{2})/(2L)$，零圆在实数平面上不存在；代数修正项 $\pi r^{2}k$ 仍然按同一公式计算。实际机构通常选取使 $r^{2}\ge0$ 的测轮位置。

#### 方向与符号

若把整条曲线反向走一遍，$A$、$s$、$k$ 同时变号，公式 (2) 仍然成立。程序中最终显示的是 $|A|$，但内部比较始终使用带符号量，因此顺时针和逆时针都能正确结算。

### 微分形式视角

可以把上面的计算写成 1-形式，这样更能看清“修正项为什么是拓扑常数”。

令

$$
\omega=\frac12 T\times dT,
\qquad
\eta=ds=dW\cdot n.
\qquad\text{(25)}
$$

由引理 2 的计算可得局部恒等式

$$
\omega=L \eta+\frac12 r^{2} d\theta+d\Phi
\qquad\text{(26)}
$$

其中

$$
\Phi=\frac12(LR\sin\alpha-R^{2}\alpha).
\qquad\text{(27)}
$$

验证：直接求导，

$$
d\Phi
=\frac12(LR\cos\alpha-R^{2})d\alpha,
$$

而 (11) 给出

$$
\omega-L\eta-\frac12r^{2}d\theta
=\frac12R^{2}d\phi
-\frac12R^{2}d\theta
+\frac12LR\cos\alpha d\alpha
=\frac12(LR\cos\alpha-R^{2})d\alpha
=d\Phi.
$$

沿闭合曲线积分 (26)：

$$
A=Ls+\pi r^{2}k_{\theta}+[\Phi]_{\gamma}.
\qquad\text{(28)}
$$

因为 $\sin\alpha$ 是周期函数，而 $\alpha$ 的净变化为 $2\pi(k_{\theta}-k_{\phi})$，所以

$$
[\Phi]_{\gamma}
=-\frac12R^{2}\cdot2\pi(k_{\theta}-k_{\phi})
=-\pi R^{2}(k_{\theta}-k_{\phi}).
\qquad\text{(29)}
$$

代入 (28) 并利用 $k_{\theta}=k_{\phi}=k$，仍然得到

$$
A=Ls+\pi r^{2}k.
$$

这就是 (2)。

> [!NOTE]
> $\Phi$ 在局部是单值函数，但在机构的构型空间上并不单值：$\alpha$ 是一个圆周坐标，$\Phi$ 含有线性项 $-R^{2}\alpha/2$，绕一圈会多出周期。等价地，$\omega-L\eta-\frac12r^{2}d\theta=d\Phi$ 是恰当形式，而 $d\theta$ 在挖去极点的平面上是闭而不恰当的 1-形式，绕一圈的周期为 $2\pi$。这个周期正是零圆修正 $\pi r^{2}$ 的来源；面积公式是 Stokes 定理在这台机构上的具体化。

### 数值实现与误差

这个程序并不做符号积分，而是把鼠标轨迹采样成折线。设采样点为

$$
T_{0},T_{1},\dots,T_{N},
$$

对每一小段计算肘关节 $E_{i}$，再取中点法向

$$
n_{i+1/2}=\frac{n_{i}+n_{i+1}}{\| n_{i}+n_{i+1}\|},
$$

并累加

$$
\Delta s_{i}=dW_{i}\cdot n_{i+1/2}.
$$

面积用折线的鞋带公式（等价于格林公式）：

$$
A_{\text{poly}}
=\frac12\sum_{i=0}^{N-1}
(T_{i}\times T_{i+1}).
\qquad\text{(30)}
$$

对光滑曲线，中点法向的测轮积分具有二阶精度，折线面积也二阶逼近真实面积；两者之差主要来自离散化。单元测试中取 3600 个采样点，几何面积与测轮面积的相对差约为 $10^{-5}$ 量级。

实际使用中更大的误差来源是：

- 手扶鼠标的抖动和采样间隔；
- 屏幕像素量化；
- 松开鼠标后自动补的闭合直线；
- 靠近可达圆环边界时描迹针被截断；
- 测轮半径、臂长等标定误差。

程序把几何面积和测轮面积都基于同一条折线计算，因此两者的比较检验的是“机械积分公式是否被正确实现”，而不是两次独立的物理测量。

### 退化情形与假设

定理的严格陈述需要排除以下退化位形：

1. **两臂共线**：$d=|R-L|$ 或 $d=R+L$。此时三角形退化，肘关节的解重根，$\beta=0$ 或 $\pi$。可以用极限过程处理；代码把描迹针限制在可达圆环内，避免越过边界。
2. **描迹针经过极点**：$T=P$。若 $R\ne L$，该点本来就不在可达圆环内；若 $R=L$，机构奇异，肘关节不唯一。代码取 $R\ne L$。
3. **肘关节分支切换**：给定 $T$ 时两圆有两个交点，物理机构固定在一个连续分支上。代码用“离上一帧肘关节更近”的交点来保持分支连续。
4. **自交曲线**：公式仍然成立，但 $A$ 是绕数加权面积，$k$ 是描迹针绕极点的圈数，可能不是 $\pm1$。代码通过累计角度并四舍五入得到 $k$。

在这些假设之外，公式是精确的，不含近似。

### 为什么这个结果可靠

1. **理想模型下是恒等式，不是拟合。** 公式 (2) 对任意闭合分段 $C^{1}$ 曲线成立，唯一的“修正”是拓扑绕数项。
2. **修正项是周期，不是误差。** $\pi r^{2}k$ 来自闭 1-形式的周期，可以事先算出，也可以用已知面积的圆标定一次。
3. **极点在图形外时与测轮位置无关。** 这解释了为什么同一台仪器可以把测轮装在描迹臂的不同位置，而不影响常规测量。
4. **标定可以消去比例误差。** 实际仪器用已知面积的圆或矩形标定“每格多少面积”，臂长和轮径的制造误差被吸收到标定系数中。
5. **数值实现可交叉验证。** 程序同时用鞋带公式和测轮积分计算同一条折线，二者在离散误差范围内一致；单元测试覆盖了极点在图形内/外、顺/逆时针、测轮位置无关性等情形。

机械层面的误差（轮子打滑、轴不平行、臂长随温度变化等）不在这个理想模型内。真实的补偿式测面仪会让测轮以两种对称姿态各测一次并取平均，以抵消轮轴微小倾斜带来的误差；这是仪器设计层面的改进，不改变上面的面积公式。

### 基础说明

本文的证明在标准 ZFC 分析中即可完成：实数用 Dedekind 分割或 Cauchy 序列构造，曲线取分段 $C^{1}$，积分取 Riemann 积分（或 Lebesgue 积分），绕数用连续角度提升定义。用到的核心事实只有：

- 微积分基本定理；
- 复合函数求导的链式法则；
- 紧区间上连续函数可取到最大值、以及连续角度提升的存在性；
- 连续形变下绕数不变。

这些都不需要超越标准分析的额外公理。若要在 CIC（如 Coq、Lean）中形式化，主要工作量在于形式化绕数与周期积分；公式本身是代数恒等式，没有隐藏的分析假设。本文不展开机器验证，但上面的推导每一步都可以逐行检查。

## 快速开始

说了半天终于到有关程序的地方了...

你可以直接运行exe，在release页面下载最新版即可。

或者源代码运行：

环境要求：Windows、Python 3.10+、[PySide6](https://pypi.org/project/PySide6/)。

```powershell
pip install -r requirements.txt
python planimeter.py
```

启动后按 `Ctrl+Alt+P`（或点击“开始测量”）截取当前屏幕并打开全屏测量层。

| 操作 | 作用 |
| --- | --- |
| `Ctrl+Alt+P` | 打开 / 关闭测量层（全局快捷键） |
| 按住左键拖动 | 沿边界描迹，松开自动闭合 |
| 拖动橙色极点 | 移动仪器位置 |
| `R` | 重新测量 |
| `B` | 显示 / 隐藏可达圆环 |
| `Z` | 显示 / 隐藏零圆 |
| `W` | 显示 / 隐藏测轮分解路径 |
| `H` | 显示 / 隐藏信息面板 |
| `Esc` | 关闭测量层 |

> [!NOTE]
> 面积单位是屏幕逻辑像素的平方（px²）。测量层使用打开瞬间的屏幕截图作为背景，不会跟随底层窗口实时刷新。

## 打包 exe

```powershell
.\build_exe.ps1
```

产物为 `dist\Planimeter.exe`，单文件约 49 MB。首次启动时 PyInstaller 需要先解压运行时，可能比源码启动慢几秒。

图标由 [assets/make_icon.py](assets/make_icon.py)（依赖 Pillow）绘制，改动后重新生成再打包：

```powershell
python assets/make_icon.py
```

> [!NOTE]
> 这是未签名的本地构建，Windows SmartScreen 可能提示“未知发布者”，选择“仍要运行”即可。若启动失败，会在 exe 同目录写入 `planimeter_error.log`。

## 文件结构

| 文件 | 内容 |
| --- | --- |
| `planimeter.py` | PySide6 界面、全屏测量层、全局快捷键、绘制与交互 |
| `mechanism.py` | 机构运动学、测轮积分、面积与闭合判定（不依赖 GUI） |
| `test_mechanism.py` | 运动学与面积公式的单元测试 |
| `test_theory_identity.py` | 理论局部恒等式的数值验证 |
| `gui_smoke.py` | GUI 冒烟测试：自动画矩形并结算，`--live` 走真实全屏路径 |
| `build_exe.ps1` | PyInstaller 打包脚本 |
| `assets/planimeter.ico` | 程序与窗口图标 |
| `assets/make_icon.py` | 图标生成脚本，输出 `assets/planimeter.ico` 与 `planimeter_preview.png` |

## 测试

```powershell
python -m unittest -v
```

测试覆盖：两臂长度约束、可达范围截断、极点在图形内/外、顺/逆时针、测轮位置无关性、零圆零读数、局部恒等式、测轮位移分解、多边形闭合结算。

GUI 冒烟测试默认离屏运行，不弹窗也不截取桌面：

```powershell
python gui_smoke.py
```

加 `--live` 会在真实桌面上短暂打开全屏测量层。两种模式都会把渲染结果写到 `.cache/gui_smoke/`，便于确认绘制是否正常，退出码非 0 表示结算失败或误差过大。

## 证明过程与代码的对应

在最开始我们给出了很详细的原理解释过程，如果你对代码实现感兴趣，可以关注这里的说明：

| 数学对象 | 代码位置 |
| --- | --- |
| 两圆交点求肘关节 | `mechanism.py` 的 `Planimeter._solve_elbow` |
| $ds=dW\cdot n$ | `Planimeter._accumulate` 中的 `ds` |
| 沿杆滑移 $dl=dW\cdot u$ | `Planimeter._accumulate` 中的 `dl` |
| 绕数 $k$ | `Planimeter.finalize` 中的 `winding = round(tracer_turn / 2π)` |
| 零圆半径 $r$ | `PlanimeterConfig.zero_radius` |
| 修正项 $\pi r^{2}k$ | `Planimeter.finalize` 中的 `correction` |
| 几何面积 | `mechanism.polygon_area` |
| 极点在图形内/外 | `mechanism.point_in_polygon` |
| 面积公式与零圆验证 | `test_mechanism.py` |
| 局部恒等式 (26) 的数值验证 | `test_theory_identity.py` |

其中 `roll_points`、`slide_points`、`wheel_points` 分别记录滚动分量路径、滑移分量路径和测轮实际轨迹，用于界面上的可视化，不参与面积公式本身。

## 作者

[NGC13009](https://github.com/NGC13009) · [GPLv3](LICENSE)
