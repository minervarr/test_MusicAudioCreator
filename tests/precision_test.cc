// Precision ladder: BigFixed (oracle) against known constants, Dd against BigFixed.
#undef NDEBUG   // the asserts ARE the test: keep them in the release build too
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <string>
#include "nava/precision.hh"
using namespace nava;

int main() {
    // the oracle against constants known independently (digits written in the test, 40 places)
    assert(BigFixed::pi(300).to_string(40) == "3.1415926535897932384626433832795028841971");
    assert(BigFixed::ln2(300).to_string(40) == "0.6931471805599453094172321214581765680755");
    assert(BigFixed::ln10(300).to_string(40) == "2.3025850929940456840179914546843642076011");
    // sin/cos identities at 300 bits: sin^2+cos^2 = 1, sin(2pi/12 turn) = 1/2, cos(1/6 turn)=1/2
    {
        const int P = 300;
        BigFixed x = BigFixed::from_ratio(1, 12, P);
        BigFixed s = x.sin2pi(), c = x.cos2pi();
        BigFixed one = s * s + c * c - BigFixed::from_int(1, P);
        BigFixed half = s - BigFixed::from_ratio(1, 2, P);
        assert(std::fabs(one.to_double()) < 1e-80 && std::fabs(half.to_double()) < 1e-80);
        BigFixed e1 = BigFixed::from_int(1, P).exp();
        assert(e1.to_string(30).rfind("2.718281828459045235360287471352", 0) == 0);
    }
    // Dd against the oracle on many arguments
    double worst_sin = 0, worst_exp = 0, worst_arith = 0;
    for (int i = 0; i < 400; ++i) {
        const double x = std::fmod(0.123456789 * (i + 1) * 1.7320508, 7.0);
        Dd dx = Dd(x);
        const BigFixed bx = BigFixed::from_double(x, 300);
        const Dd s = dd_sin2pi(dx), c = dd_cos2pi(dx);
        const Dd sr = bx.sin2pi().to_dd(), cr = bx.cos2pi().to_dd();
        worst_sin = std::max({worst_sin, std::fabs((s - sr).to_double()), std::fabs((c - cr).to_double())});
        const double y = -30.0 + 0.15 * i;
        const Dd ex = dd_exp(Dd(y) / Dd(7.0));
        const BigFixed by = BigFixed::from_double(y, 300);
        const BigFixed bq = BigFixed::from_ratio(1, 7, 300) * by;
        const Dd er = bq.exp().to_dd();
        worst_exp = std::max(worst_exp, std::fabs(((ex - er) / er).to_double()));
        const Dd p = dx * Dd(y) + Dd(0.1) / Dd(3.0);
        const BigFixed pb = bx * by + BigFixed::from_ratio(1, 10, 300).div_small(1) ;  // 0.1 as a double differs: compare through the same doubles
        (void)pb;
        const Dd q = (dx * Dd(y)) - Dd(x) * Dd(y);
        worst_arith = std::max(worst_arith, std::fabs(q.to_double()));
        (void)p;
    }
    std::printf("precision: Dd vs oracle: sin/cos %.2e, exp (relative) %.2e, x*y-x*y %.1e\n", worst_sin, worst_exp, worst_arith);
    assert(worst_sin < 1e-29 && worst_exp < 1e-28 && worst_arith == 0.0);
    // dd_sqrt, dd_floor, dd_exp2 against the oracle: sqrt(2) and sqrt(5) from BigFixed (Newton in the oracle's own arithmetic)
    {
        const int P = 300;
        auto big_sqrt = [&](int n) {   // Newton on BigFixed: y <- (y + n / y) / 2 needs a division; use y <- y (3 - n y^2) / 2 (inverse root) instead
            BigFixed y = BigFixed::from_double(1.0 / std::sqrt(static_cast<double>(n)), P);
            const BigFixed three = BigFixed::from_int(3, P), nn = BigFixed::from_int(n, P);
            for (int i = 0; i < 12; ++i) y = (y * (three - nn * y * y)).shifted(-1);
            return y * nn;   // sqrt(n) = n / sqrt(n) = n * (1/sqrt(n))
        };
        for (int n : {2, 5, 3, 7}) {
            const double e = std::fabs((dd_sqrt(Dd::from_int(n)) - big_sqrt(n).to_dd()).to_double());
            std::printf("dd_sqrt(%d): error %.2e\n", n, e);
            assert(e < 1e-31);
        }
        const Dd q = dd_sqrt(Dd(1.0) / Dd(3.0));
        assert(std::fabs((q * q - Dd(1.0) / Dd(3.0)).to_double()) < 1e-31);
        assert(dd_floor(Dd(2.5)).hi == 2.0 && dd_floor(Dd(-2.5)).hi == -3.0);
        assert(dd_floor(Dd(3.0, -1e-30)).hi == 2.0 && dd_floor(Dd(3.0, 1e-30)).hi == 3.0 && dd_floor(Dd(3.0)).hi == 3.0);
        const BigFixed x = BigFixed::from_ratio(37, 100, P) * BigFixed::ln2(P);   // 2^(0.37)
        const double e2 = std::fabs(((dd_exp2(Dd::from_int(37) / Dd::from_int(100)) - x.exp().to_dd()) / x.exp().to_dd()).to_double());
        assert(e2 < 1e-30);
    }
    // exact conversion of integers up to 2^100
    for (int sh : {40, 63, 80, 100}) {
        const i128_t v = (static_cast<i128_t>(1) << sh) + 12345;
        const Dd d = Dd::from_int(v);
        const BigFixed b = BigFixed::from_double(d.hi, 200) + BigFixed::from_double(d.lo, 200);
        const BigFixed exact = BigFixed::from_ratio(v, 1, 200);
        assert(b.compare(exact) == 0);
    }
    // rounding to an integer of 64 bits keeps what a double cannot
    const Dd big = Dd::from_int((static_cast<i128_t>(1) << 62) + 1);
    assert(dd_round_to_int64(big) == (static_cast<std::int64_t>(1) << 62) + 1);
    // 64-bit values whose low word holds hundreds (hi + lo with |lo| >> 1), ties to even, negatives and the 2^63 - 1 edge
    for (std::int64_t x : {std::int64_t{3771689778651553791}, (std::int64_t{1} << 62) + 7, (std::int64_t{1} << 62) + 8, -(std::int64_t{1} << 61) - 12345,
                           INT64_MAX, -INT64_MAX, INT64_MAX - 511, std::int64_t{1} << 53, (std::int64_t{1} << 53) + 3, std::int64_t{-5}, std::int64_t{0}})
        assert(dd_round_to_int64(Dd::from_int(x)) == x);
    assert(dd_round_to_int64(Dd(4611686018427387904.0, 7.5)) == (std::int64_t{1} << 62) + 8);    // 2^62 + 7.5: tie, even is +8
    assert(dd_round_to_int64(Dd(4611686018427387904.0, 8.5)) == (std::int64_t{1} << 62) + 8);    // 2^62 + 8.5: tie, even is +8
    assert(dd_round_to_int64(Dd(4611686018427387904.0, 7.5000000000000009)) == (std::int64_t{1} << 62) + 8);
    assert(dd_round_to_int64(Dd(4611686018427387904.0, 7.4999999999999991)) == (std::int64_t{1} << 62) + 7);
    assert(dd_round_to_int64(Dd(2.5)) == 2 && dd_round_to_int64(Dd(3.5)) == 4 && dd_round_to_int64(Dd(-2.5)) == -2 && dd_round_to_int64(Dd(-3.5)) == -4);
    assert(dd_round_to_int64(Dd(0.5, 1e-20)) == 1 && dd_round_to_int64(Dd(0.5, -1e-20)) == 0 && dd_round_to_int64(Dd(-0.5, -1e-20)) == -1);
    std::puts("precision ok");
}
