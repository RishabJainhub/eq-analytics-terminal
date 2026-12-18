"""Currency and number formatting shared by the Streamlit app."""

_CURRENCY_SYMBOLS = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£", "JPY": "¥", "CNY": "¥",
                     "HKD": "HK$", "CAD": "C$", "AUD": "A$"}


def cur_sym(currency):
    c = (currency or "USD").upper()
    return _CURRENCY_SYMBOLS.get(c, c + " ")


def _indian_group(n):
    """Indian digit grouping: 1234567 -> '12,34,567'."""
    neg, s = n < 0, str(int(round(abs(n))))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = head + "," + tail
    return ("-" if neg else "") + s


def fmt_price(v, currency="USD"):
    if (currency or "USD").upper() == "INR":
        return f"₹{_indian_group(v)}" if abs(v) >= 1000 else f"₹{v:,.2f}"
    sym = cur_sym(currency)
    return f"{sym}{v:,.2f}" if abs(v) < 1000 else f"{sym}{v:,.0f}"


def fmt_money_m(v, currency="USD", plain=False):
    """Format an amount given in *millions* of ``currency``; INR is shown in crore
    (1 Cr = 10M). ``plain=True`` avoids symbols the PDF font cannot encode."""
    c = (currency or "USD").upper()
    if c == "INR":
        return f"{'INR ' if plain else '₹'}{_indian_group(v / 10)} Cr"
    sym = (c + " ") if plain and c != "USD" else cur_sym(c)
    return f"{sym}{v:,.0f}M"
