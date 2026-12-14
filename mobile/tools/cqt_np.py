"""Nachbau von librosa.hybrid_cqt (Parameter von lv-chordia) in schlichtem numpy.

Dient als Vorlage für www/js/cqt.js: gleiche Schritte, gleiche Reihenfolge.
"""
import numpy as np

SR = 22050
HOP = 512
BPO = 36
NBINS = 288
FMIN = 440.0 * 2 ** ((18 - 69) / 12)     # F#0
HANN_BW = 1.50018310546875                # librosa.filters.window_bandwidth('hann')


def hann(n):  # scipy.signal.get_window('hann', n) (periodisch)
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)


def halfband_fir(ntaps=161, cutoff=0.47, beta=9.0):
    """Tiefpass für Dezimierung um 2 (cutoff relativ zur alten Nyquist-Frequenz/2*2)."""
    m = np.arange(ntaps) - (ntaps - 1) / 2
    h = cutoff * np.sinc(cutoff * m) * np.kaiser(ntaps, beta)
    return h / h.sum()


FIR = halfband_fir()


def downsample2(y):
    """y -> y halb so schnell, mit scale=True (Faktor sqrt(2)) wie librosa.resample."""
    n_out = int(np.ceil(len(y) / 2))
    z = np.convolve(y, FIR, mode="same")
    return z[0:2 * n_out:2][:n_out] * np.sqrt(2.0)


def alpha_const():
    r = 2.0 ** (2.0 / BPO)
    return (r - 1) / (r + 1)


def wavelet_lengths(freqs, sr):
    a = alpha_const()
    Q = 1.0 / a
    lengths = Q * sr / freqs
    cutoff = max(freqs * (1 + 0.5 * HANN_BW / Q))
    return lengths, cutoff


def filter_fft(sr, freqs, hop=None, sparsity=0.01):
    lengths, _ = wavelet_lengths(freqs, sr)
    max_len = int(2.0 ** np.ceil(np.log2(lengths.max())))
    n_fft = max_len
    if hop is not None and n_fft < 2.0 ** (1 + np.ceil(np.log2(hop))):
        n_fft = int(2.0 ** (1 + np.ceil(np.log2(hop))))
    basis = np.zeros((len(freqs), n_fft), dtype=complex)
    for i, (L, f) in enumerate(zip(lengths, freqs)):
        k = np.arange(-L // 2, L // 2, dtype=float)
        sig = np.exp(1j * k * 2 * np.pi * f / sr) * hann(len(k))
        sig /= np.abs(sig).sum()
        # pad_center auf max_len, dann (implizit) mit Nullen auf n_fft
        lpad = (max_len - len(sig)) // 2
        basis[i, lpad:lpad + len(sig)] = sig
    basis *= lengths[:, None] / float(n_fft)
    fb = np.fft.fft(basis, axis=1)[:, : n_fft // 2 + 1]
    # sparsify_rows
    mags = np.abs(fb)
    norms = mags.sum(axis=1, keepdims=True)
    srt = np.sort(mags, axis=1)
    cum = np.cumsum(srt / norms, axis=1)
    idx = np.argmin(cum < sparsity, axis=1)
    thr = srt[np.arange(len(freqs)), idx]
    fb = fb * (mags >= thr[:, None])
    return fb, n_fft


def stft(y, n_fft, hop, window):
    yp = np.pad(y, n_fft // 2)
    n_frames = 1 + (len(yp) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n_frames)[:, None]
    return np.fft.rfft(yp[idx] * window[None, :], axis=1).T   # (n_fft/2+1, T)


def hybrid_cqt(y, tuning):
    fmin = FMIN * 2.0 ** (tuning / BPO)
    freqs = fmin * 2.0 ** (np.arange(NBINS) / BPO)
    lengths, _ = wavelet_lengths(freqs, SR)
    pseudo = 2.0 ** np.ceil(np.log2(lengths)) < 2 * HOP
    n_ps = int(pseudo.sum())
    n_full = NBINS - n_ps
    # --- pseudo-CQT (obere Bins) ---
    fq = freqs[n_full:]
    fb, n_fft = filter_fft(SR, fq, hop=HOP)
    D = np.abs(stft(y, n_fft, HOP, hann(n_fft)))
    C_ps = np.abs(fb).dot(D) / np.sqrt(n_fft)
    # --- volle CQT (untere Bins), oktavweise ---
    ff = freqs[:n_full]
    _, cutoff = wavelet_lengths(ff, SR)
    n_oct = int(np.ceil(n_full / BPO))
    nyq = SR / 2
    c1 = max(0, int(np.ceil(np.log2(nyq / cutoff)) - 1) - 1)
    twos, h = 0, HOP
    while h % 2 == 0:
        twos += 1
        h //= 2
    c2 = max(0, twos - n_oct + 1)
    ds = min(c1, c2)
    my_y, my_sr, my_hop = y, float(SR), HOP
    for _ in range(ds):
        my_y = downsample2(my_y)
        my_sr /= 2
        my_hop //= 2
    sr_base = my_sr
    resp = []
    for i in range(n_oct):
        hi = n_full - BPO * i
        lo = max(0, hi - BPO)
        fo = ff[lo:hi]
        fb, n_fft = filter_fft(my_sr, fo)
        fb = fb * np.sqrt(sr_base / my_sr)
        D = stft(my_y, n_fft, my_hop, np.ones(n_fft))
        resp.append(fb.dot(D))
        if i < n_oct - 1:
            f_next = ff[lo - 1]
            if my_hop % 2 == 0 and f_next <= my_sr / 5:
                my_hop //= 2
                my_sr /= 2
                my_y = downsample2(my_y)
    T = min([r.shape[1] for r in resp] + [C_ps.shape[1]])
    full = np.zeros((n_full, T), dtype=complex)
    end = n_full
    for r in resp:
        full[end - r.shape[0]:end] = r[:, :T]
        end -= r.shape[0]
    Lb, _ = wavelet_lengths(ff, sr_base)
    full = np.abs(full) / np.sqrt(Lb)[:, None]
    return np.vstack([full, C_ps[:, :T]]).T.astype(np.float32)   # (T, 288)


def estimate_tuning(y, sr=SR, bpo=BPO, n_fft=2048):
    """librosa.estimate_tuning (piptrack, Median-Schwelle, Histogramm 0.01)."""
    hop = n_fft // 4
    S = np.abs(stft(y, n_fft, hop, hann(n_fft)))
    freqs = np.arange(n_fft // 2 + 1) * sr / n_fft
    fmask = (freqs >= 150) & (freqs < 4000)
    ref = 0.1 * S.max(axis=0, keepdims=True)
    pk = np.zeros_like(S, dtype=bool)
    pk[1:-1] = (S[1:-1] > S[:-2]) & (S[1:-1] >= S[2:])
    pk &= fmask[:, None] & (S > ref)
    k, t = np.nonzero(pk)
    c, p, m = S[k, t], S[k + 1, t], S[k - 1, t]
    a = p + m - 2 * c
    b = 0.5 * (p - m)
    valid = np.abs(b) < np.abs(a)
    shift = np.where(valid, -b / np.where(a == 0, 1, a), 0.0)
    mag = c + 0.5 * b * shift
    pitch = (k + shift) * sr / n_fft
    ok = pitch > 0
    thr = np.median(mag[ok]) if ok.any() else 0
    f = pitch[(mag >= thr) & ok]
    if f.size == 0:
        return 0.0
    res = np.mod(bpo * np.log2(f / (440.0 / 16)), 1.0)
    res[res >= 0.5] -= 1.0
    bins = np.linspace(-0.5, 0.5, 101)
    counts, edges = np.histogram(res, bins)
    return float(edges[np.argmax(counts)])
