"""Unrounded relative MIP gap for the 0.001% benchmark."""
import math

TARGET = 1e-5


def configure_gap(model):
    tolerances = model.parameters.mip.tolerances
    tolerances.mipgap.set(TARGET)
    tolerances.absmipgap.set(0.0)
    if tolerances.mipgap.get() != TARGET or tolerances.absmipgap.get() != 0:
        raise RuntimeError("CPLEX did not accept gap settings")


def report_status(label, gap):
    if label not in ("Optimal", "OptimalTolerance"):
        return label
    if gap is None or not math.isfinite(gap) or gap < 0:
        raise ValueError("Missing or invalid relative gap")
    return "Optimal" if gap <= TARGET else "Feasible"
