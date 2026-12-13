# Disc timing

The printed face turns counterclockwise in about 28.126 seconds. Later holes lie clockwise. The trailing edge drives a four-point plucker. Tine release follows engagement. Five reference discs support an effective travel estimate of 2.2 mm at nominal 0.116 inch hole diameter. This is an aggregate fit. The separate mechanical contributions and exact reset instant remain unknown.

For track radius r, hole diameter d and travel s in the same units, the model advances the hole center by 2 asin(d / (4r)) + asin(s / r) radians. Multiply by the revolution time divided by 2π to get seconds. The inner notes need more angular advance. Recompute each center when changing hole size. The model’s travel term still needs validation with new sizes and stock.

[Geometry implementation](../src/symphonium_disc_maker/geometry.py) · [Test plan](TEST_DISC.md)
