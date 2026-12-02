"""Independent arithmetic oracle for native offline kernels (Python 3.10+)."""
import argparse
import ctypes as C
import json
import math
from pathlib import Path
import random
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('library', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    lib = C.CDLL(str(args.library.resolve()))
    box, fir = lib.ri_box, lib.ri_fir_q15
    fptr, iptr, qptr = C.POINTER(C.c_float), C.POINTER(C.c_int16), C.POINTER(C.c_int64)
    box.argtypes = [fptr, fptr, C.c_size_t, C.c_size_t]
    fir.argtypes = [iptr, iptr, qptr, C.c_size_t, C.c_size_t]
    box.restype = fir.restype = C.c_int
    rng = random.Random(826602)
    comparisons = 0
    max_box_error = 0.0
    for n in [1, 2, 7, 32, 257, 4096]:
        x = (C.c_float*n)(*[rng.uniform(-1, 1) for _ in range(n)])
        for width in [1, 2, 7, 32, 256]:
            y = (C.c_float*n)()
            assert box(x, y, n, width) == 0
            for i in range(n):
                expected = math.fsum(x[max(0, i-width+1):i+1])/width
                err = abs(y[i]-expected)
                max_box_error = max(max_box_error, err)
                assert err <= 6e-8, (n, width, i, err)
                comparisons += 1
        xq = (C.c_int16*n)(*[rng.randrange(-32768, 32768) for _ in range(n)])
        for taps in [1, 2, 7, 32, 256]:
            h = (C.c_int16*taps)(*[rng.randrange(-32768, 32768) for _ in range(taps)])
            yq = (C.c_int64*n)()
            assert fir(xq, h, yq, n, taps) == 0
            for i in range(n):
                assert yq[i] == sum(xq[i-j]*h[j] for j in range(min(taps, i+1)))
                comparisons += 1
    xq = (C.c_int16*256)(*([-32768]*256))
    yq = (C.c_int64*256)()
    assert fir(xq, xq, yq, 256, 256) == 0 and yq[-1] == 2**38
    assert fir(xq, xq, yq, 256, 257) == -1
    xf = (C.c_float*1)(float('nan'))
    yf = (C.c_float*1)(123)
    assert box(xf, yf, 1, 1) == -2 and yf[0] == 123
    assert box(xf, yf, 1, 0) == -1
    n = 4096
    x = (C.c_float*n)(*[rng.uniform(-1, 1) for _ in range(n)])
    y = (C.c_float*n)()
    xq = (C.c_int16*n)(*[rng.randrange(-32768, 32768) for _ in range(n)])
    h = (C.c_int16*32)(*[rng.randrange(-32768, 32768) for _ in range(32)])
    yq = (C.c_int64*n)()
    def measure(fn):
        for _ in range(10):
            assert fn() == 0
        t = time.perf_counter()
        for _ in range(1000):
            assert fn() == 0
        return (time.perf_counter()-t)*1e3/1000
    out = {'schema':'receiver-inference-native-oracle-v1', 'status':'PASS',
           'sampleComparisons': comparisons, 'maxBoxAbsError':max_box_error,
           'q15Exact':True, 'boundaryChecks':4,
           'hostBenchmark':{'samples':n,'repeats':1000,'box32Ms':measure(lambda: box(x,y,n,32)),
                            'fir32Q15Ms':measure(lambda: fir(xq,h,yq,n,32))},
           'scope':'Native host timings include ctypes call overhead; no embedded timing claim.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
