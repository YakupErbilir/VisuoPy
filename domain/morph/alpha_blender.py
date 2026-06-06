import numpy as np

def ease_linear(t):
    return t

def ease_sigmoid(t, k=10):
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return 1.0 / (1.0 + np.exp(-k * (t - 0.5)))

def ease_in(t):
    return t * t

def ease_out(t):
    return 1.0 - (1.0 - t) * (1.0 - t)

def get_alpha(step, total_steps, easing="linear"):
    t = step / float(total_steps - 1) if total_steps > 1 else 1.0
    if easing == "sigmoid":
        return ease_sigmoid(t)
    if easing == "ease-in":
        return ease_in(t)
    if easing == "ease-out":
        return ease_out(t)
    return ease_linear(t)

