
from datetime import datetime

DATA_UNITS = {
    "B": 1,
    "K": 1000,
    "M": 1000000,
    "G": 1000000000,
    "T": 1000000000000,
    "P": 1000000000000000,
    "E": 1000000000000000000,
    "Z": 1000000000000000000000,
}

def toTimeString(stamp: float) -> str:
    dt = datetime.fromtimestamp(stamp)
    return dt.strftime("%m/%d/%y %H:%M")

def toSizeString(size: float) -> str:
    bestUnit = "B", 1.0, 0
    for unit in DATA_UNITS.keys():
        unitSize = float(DATA_UNITS[unit])
        divisor = size / unitSize
        if divisor > 0.9994 and divisor < 999.4:
            bestUnit = unit, unitSize, 0 if divisor > 100.0 else 1 if divisor > 10.0 else 2
    return ("{:." + str(bestUnit[2]) + "f}").format(size / bestUnit[1]) + bestUnit[0]