"""Count agreement for a single independently checked batch or frame."""


def agreement(raw, verified):
    if verified is None or verified=='':
        return 'Not verified'
    if verified==0:
        return 'Empty verified' if raw==0 else f'{raw} false counts'
    # Round to two decimal places without reporting a perfect match on a small nonzero error.
    difference=abs(raw-verified)
    if not difference:return '100.00%'
    units=max(0,((verified-difference)*20000+verified)//(2*verified))
    if units==10000:return '>99.99%'
    return f'{units/100:.2f}%'


def metrics(row):
    if len(row)<17:return ['','','','Not verified']
    raw,truth=row[15:17]
    return [raw,truth,'' if truth=='' else abs(raw-truth),agreement(raw,truth)]

