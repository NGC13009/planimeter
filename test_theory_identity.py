"""验证 README.md 中“数学原理与严格证明”的局部恒等式。

恒等式：
    omega = L*eta + (1/2) r^2 dtheta + dPhi
其中
    omega = (1/2) T x dT
    eta   = dW . n
    Phi   = (1/2)(L R sin(alpha) - R^2 alpha)
"""

import math
import random
import unittest


def identity_error(R, L, w, phi, theta, dphi, dtheta):
    u = (math.cos(theta), math.sin(theta))
    n = (-u[1], u[0])
    nphi = (-math.sin(phi), math.cos(phi))
    e = (R * math.cos(phi), R * math.sin(phi))
    t = (e[0] + L * u[0], e[1] + L * u[1])

    de = (R * dphi * nphi[0], R * dphi * nphi[1])
    dt = (de[0] + L * dtheta * n[0], de[1] + L * dtheta * n[1])
    dw = (de[0] + w * dtheta * n[0], de[1] + w * dtheta * n[1])

    omega = 0.5 * (t[0] * dt[1] - t[1] * dt[0])
    eta = dw[0] * n[0] + dw[1] * n[1]

    alpha = theta - phi
    r2 = R * R + L * L - 2 * L * w
    dphi_value = 0.5 * (L * R * math.cos(alpha) - R * R) * (dtheta - dphi)

    lhs = omega - L * eta - 0.5 * r2 * dtheta
    return abs(lhs - dphi_value)


class TheoryIdentityTest(unittest.TestCase):
    def test_local_area_identity(self):
        random.seed(11)
        for _ in range(50):
            R = random.uniform(300.0, 700.0)
            L = random.uniform(250.0, R)
            w = random.uniform(20.0, L)
            phi = random.uniform(-math.pi, math.pi)
            theta = random.uniform(-math.pi, math.pi)
            dphi = random.uniform(-1e-4, 1e-4)
            dtheta = random.uniform(-1e-4, 1e-4)
            err = identity_error(R, L, w, phi, theta, dphi, dtheta)
            self.assertLess(err, 1e-9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
