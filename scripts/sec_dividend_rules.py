"""Frozen rules that turn issuer filings into dividend declarations and pair them
with an ex-date index (v3 amendment of 13-dec-2026, rules version 2).

`declarations` reads one document: a sentence, or one clause of it, counts when
it names exactly one payment date and one record date, with one amount per
share in it or in one of the three sentences before it that mention a
dividend. Amounts bound to preferred or depositary shares or debt, earlier
amounts of an increase ("from $1.42 to $1.52") and annualized rates are not
the amount. `match_events` pairs each indexed ex-date of a window with
declarations.

Version 1 was a draft measured once and never registered (see the amendment's
trial log). The amendment pins this file by its SHA-256. A different rule goes
in a new file registered by a dated commit and decides only later cuts, so an
origin is never decided again with rules written after its cut.
"""
import datetime as dt
import re
from html.parser import HTMLParser

VERSION = "sec-dividend-declaration-v2"
MAX_RECORD_TO_PAY_DAYS = 120
MAX_RECORD_AFTER_EX_DAYS = 4
AMOUNT_TOLERANCE = 0.0005
FLOAT_SLACK = 1e-9
EARLIER_SENTENCES = 3

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7,
          "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
DATE = re.compile(
    r"\b(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,?\s+)?"
    r"(?P<month>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+"
    r"(?P<day>\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(?P<year>20\d\d)\b)?"
    r"|\b(?P<nm>\d{1,2})/(?P<nd>\d{1,2})/(?P<ny>20\d\d|\d\d)\b")
PAY_CUE = re.compile(r"\b(payable|paid|pay|payment date|payment|distributed)\b", re.I)
RECORD_CUE = re.compile(r"\b(of record|record date|record holders|holders of record|record as of|record on)\b", re.I)
# "$70 billion" is not an amount per share.
AMOUNT = re.compile(r"\$\s?(?P<dollars>\d{1,4}(?:\.\d+)?)(?![\d.,]*\s*(?:million|billion|thousand|trillion)\b)"
                    r"|\b(?P<cents>\d{1,3}(?:\.\d+)?)\s*cents\b", re.I)
# What may follow an amount per share: "($1.63) per share", "$0.17 common per share",
# "$1.15 quarterly dividend per share", "$0.7075 on each outstanding share".
PER_SHARE = re.compile(r"^\s*\)?\s*(?:(?:quarterly|cash|regular|common|interim|final|special|dividends?)\s+){0,3}"
                       r"(?:per|a|for each|on each)\s+(?:(?:outstanding|common|ordinary|class\s+[a-c]|"
                       r"shares?\s+of)\s+)*(?:share|stock)\b", re.I)
# What may precede an amount stated without "per share": "a quarterly cash dividend of $0.21 payable".
LEAD = re.compile(r"\b(?:dividends?|distributions?)\s+(?:of|in the amount of|totall?ing|to)\s*$", re.I)
TOTAL = re.compile(r"\b(?:totall?ing|total of|aggregate of|combined)\s*$", re.I)
PRIOR = re.compile(r"\bfrom\s*$", re.I)
ANNUAL_AFTER = re.compile(r"^\s*\)?[^,;.()$]{0,40}?\b(?:annuali[sz]ed|annual\s+(?:rate|basis)|annually|per year|"
                          r"a year|per annum)\b", re.I)
ANNUAL_BEFORE = re.compile(r"\b(?:annuali[sz]ed|annual\s+(?:dividend\s+)?(?:rate|basis)|"
                           r"(?:equates|equivalent|equal|amounts)\s+to\s+an?\s+annual\b[^$.;]{0,20}|"
                           r"indicated\s+annual\b[^$.;]{0,20})[^$.;]{0,25}$", re.I)
OTHER_CLASS = re.compile(r"(?i:\b(?:preferred|depositary|debentures?|notes?)\b)|\bSeries\s+[A-Z]{1,2}\b")
COMMON = re.compile(r"\bcommon\b", re.I)
DIVIDEND = re.compile(r"\bdividends?\b", re.I)
SENTENCE_END = re.compile(r"[.;]\s+(?=[A-Z(\"'])")
CLAUSE_END = re.compile(r";\s+|,\s+(?:and|while|whereas)\s+", re.I)
# Words after which a period does not end a sentence ("U.S. Bancorp", "Feb. 13").
ABBREVIATIONS = {"inc", "corp", "co", "no", "nos", "ltd", "jan", "feb", "mar", "apr", "jun", "jul", "aug",
                 "sep", "sept", "oct", "nov", "dec", "st", "mr", "ms", "dr", "vs", "u.s", "s", "u", "n.a", "l.p"}
BLOCK_TAGS = {"p", "div", "br", "tr", "li", "table", "h1", "h2", "h3", "h4", "h5", "h6",
              "title", "section", "article", "ul", "ol", "dl", "dt", "dd", "hr", "body"}
CELL_TAGS = {"td", "th"}
HIDDEN_TAGS = {"script", "style", "ix:header"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in HIDDEN_TAGS:
            self.hidden += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in CELL_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in HIDDEN_TAGS:
            self.hidden = max(0, self.hidden - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in CELL_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(re.sub(r"\s+", " ", data.replace("\xa0", " ")))


def paragraphs(raw):
    """Plain-text paragraphs of an HTML or text document."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    if re.search(r"<(html|body|p|div|table|font|span)\b", text[:20000], re.I):
        parser = _Text()
        parser.feed(text)
        parser.close()
        blocks = "".join(parser.parts).split("\n")
    else:
        blocks = re.split(r"\n\s*\n", text.replace("\r", ""))
    output = []
    for block in blocks:
        block = re.sub(r"\s+", " ", block.replace("\xa0", " ")).strip()
        if block:
            output.append(block)
    return output


def sentences(paragraph):
    output, begin = [], 0
    for match in SENTENCE_END.finditer(paragraph):
        word = re.search(r"([A-Za-z.]+)$", paragraph[begin:match.start()])
        if match.group(0)[0] == "." and word and word.group(1).lower().strip(".") in ABBREVIATIONS:
            continue
        output.append(paragraph[begin:match.start() + 1].strip())
        begin = match.end()
    output.append(paragraph[begin:].strip())
    return [s for s in output if s]


def _two_digit_year(value):
    year = int(value)
    return year + 2000 if year < 100 else year


def dates_in(sentence):
    """(start, end, month, day, year or None) for each date written in the sentence."""
    found = []
    for match in DATE.finditer(sentence):
        if match.group("month"):
            month = MONTHS[match.group("month")[:4].lower().rstrip("t")] if match.group("month")[:4].lower() == "sept" \
                else MONTHS[match.group("month")[:3].lower()]
            day = int(match.group("day"))
            year = int(match.group("year")) if match.group("year") else None
        else:
            month, day, year = int(match.group("nm")), int(match.group("nd")), _two_digit_year(match.group("ny"))
        if 1 <= month <= 12 and 1 <= day <= 31:
            found.append((match.start(), match.end(), month, day, year))
    return found


def _role(sentence, start, previous_end):
    """'pay' or 'record' from the closest cue before the date, after the previous date."""
    window = sentence[previous_end:start]
    best = None
    for role, cue in (("pay", PAY_CUE), ("record", RECORD_CUE)):
        for match in cue.finditer(window):
            distance = len(window) - match.end()
            if distance <= 90 and (best is None or distance < best[1]):
                best = (role, distance)
    return best[0] if best else None


def _roles(text):
    """Distinct payment and record dates of a text, each as (month, day, year)."""
    roles = {"pay": [], "record": []}
    previous_end, previous_role = 0, None
    for start, end, month, day, year in dates_in(text):
        role = _role(text, start, previous_end)
        # "payable on May 1 and August 1": a date joined to the previous one by a
        # bare connector shares its role.
        if role is None and previous_role and re.fullmatch(r"[\s,;]*(and|or|&)?[\s,;]*",
                                                           text[previous_end:start], re.I):
            role = previous_role
        if role and (month, day, year) not in roles[role]:
            roles[role].append((month, day, year))
        previous_end, previous_role = end, role
    return roles


def _single(roles):
    return len(roles["pay"]) == 1 and len(roles["record"]) == 1


def _scope(sentence):
    """The sentence, or its only clause, that states one payment and one record date.

    "The preferred dividend is payable on November 15 to holders of record as of
    November 1, and the common stock dividend is payable on December 14 to holders
    of record as of December 7" yields the clause about the common stock.
    """
    roles = _roles(sentence)
    if not roles["pay"] or not roles["record"]:
        return None, None
    if _single(roles):
        return sentence, roles
    # Clauses end at "; " or ", and"; a piece without both dates joins the next
    # one, so "Class A, Class B, and Class C shares" stays inside its clause.
    parts, begin = [], 0
    for match in CLAUSE_END.finditer(sentence):
        parts.append((begin, match.start()))
        begin = match.end()
    parts.append((begin, len(sentence)))
    merged, first = [], None
    for begin, end in parts:
        first = begin if first is None else first
        found = _roles(sentence[first:end])
        if found["pay"] and found["record"]:
            merged.append(sentence[first:end])
            first = None
    if first is not None:
        merged.append(sentence[first:])
    parts = merged
    clauses = [(part, _roles(part)) for part in parts]
    usable = [(part, found) for part, found in clauses
              if _single(found) and not (OTHER_CLASS.search(part) and not COMMON.search(part))]
    if len(usable) == 1:
        return usable[0]
    return sentence, None


def _resolve(month, day, year, anchor_year, filed):
    candidates = [year] if year else [anchor_year, anchor_year + 1] if anchor_year else [filed.year, filed.year + 1]
    for value in candidates:
        try:
            value_date = dt.date(value, month, day)
        except ValueError:
            continue
        if year or value_date >= filed - dt.timedelta(days=90):
            return value_date
    return None


def _binding(tail):
    """'common', 'other' or None: the class named first right after an amount per share."""
    head = re.split(r"[,;()$]|\bpayable\b|\bpaid\b", tail, maxsplit=1)[0][:120]
    other, common = OTHER_CLASS.search(head), COMMON.search(head)
    if other and (not common or other.start() < common.start()):
        return "other"
    return "common" if common else None


def _amounts(text):
    """Amounts per share stated in a text, each with what it is bound to.

    An amount counts when "per share" (or alike) follows it, when it follows
    "dividend of", or when it follows "to" after an earlier amount introduced by
    "from". Annualized rates and amounts in millions are left out.
    """
    output, earlier_from = [], False
    for match in AMOUNT.finditer(text):
        before, tail = text[:match.start()], text[match.end():]
        per_share = PER_SHARE.match(tail)
        increase = earlier_from and re.search(r"\bto\s*$", before, re.I)
        if not (per_share or LEAD.search(before) or increase):
            continue
        if ANNUAL_AFTER.match(tail) or ANNUAL_BEFORE.search(before):
            continue
        value = float(match.group("dollars")) if match.group("dollars") else float(match.group("cents")) / 100
        prior = bool(PRIOR.search(before))
        earlier_from = earlier_from or prior
        output.append({"value": round(value, 6), "bound": _binding(tail),
                       "total": bool(TOTAL.search(before)), "prior": prior})
    return output


def _amount_choice(found):
    """Distinct candidate amounts once other classes, components and earlier amounts are set aside."""
    values = [item for item in found if item["bound"] != "other"]
    totals = [item for item in values if item["total"]]
    if totals:
        values = totals
    elif any(not item["prior"] for item in values):
        values = [item for item in values if not item["prior"]]
    return sorted({item["value"] for item in values}), any(item["bound"] == "common" for item in values)


def declarations(text, filed):
    """Dividend declarations (amount, record date, pay date) stated in a document.

    A sentence counts when it, or exactly one of its clauses, names one payment
    date and one record date; the amount per share comes from that clause, the
    rest of the sentence or, when they have none, the closest of the three
    earlier sentences that mentions a dividend and states an amount. Declarations
    for preferred or depositary shares or debt are left out, and so is any
    sentence whose amount or dates stay ambiguous.
    """
    if isinstance(filed, str):
        filed = dt.date.fromisoformat(filed)
    found, skipped = [], []
    flat = [sentence for paragraph in (paragraphs(text) if not isinstance(text, list) else text)
            for sentence in sentences(paragraph)]
    for index, sentence in enumerate(flat):
        if not (PAY_CUE.search(sentence) and RECORD_CUE.search(sentence)):
            continue
        earlier = flat[max(0, index - EARLIER_SENTENCES):index]
        if not DIVIDEND.search(sentence) and not any(DIVIDEND.search(item) for item in earlier):
            continue
        scope, roles = _scope(sentence)
        if scope is None:
            continue
        excerpt = sentence[:600]
        if roles is None:
            skipped.append({"reason": "several_dates", "excerpt": excerpt})
            continue
        if OTHER_CLASS.search(scope) and not COMMON.search(scope):
            skipped.append({"reason": "other_security", "excerpt": excerpt})
            continue
        # The closest text with an amount for this class decides; amounts bound
        # to preferred shares or debt are passed over.
        choice, passed_over = [], False
        for candidate in [scope, sentence] + [item for item in reversed(earlier) if DIVIDEND.search(item)]:
            amounts = _amounts(candidate)
            if not amounts:
                continue
            choice, _ = _amount_choice(amounts)
            if choice or any(item["bound"] != "other" for item in amounts):
                source = candidate
                break
            passed_over = True
        else:
            source = None
        if not choice and passed_over:
            skipped.append({"reason": "other_security", "excerpt": excerpt})
            continue
        if len(choice) != 1:
            context = " … ".join(item[:300] for item in earlier[-2:])
            skipped.append({"reason": "no_amount" if not choice else "several_amounts", "excerpt": excerpt,
                            "context": context[:600]})
            continue
        (pm, pd, py), (rm, rd, ry) = roles["pay"][0], roles["record"][0]
        record = _resolve(rm, rd, ry, py, filed)
        pay = _resolve(pm, pd, py, record.year if record else ry, filed) if record else None
        if record and pay and pay < record and not py:
            pay = _resolve(pm, pd, record.year + 1, None, filed)
        if not record or not pay or not (record <= pay <= record + dt.timedelta(days=MAX_RECORD_TO_PAY_DAYS)):
            skipped.append({"reason": "implausible_dates", "excerpt": excerpt})
            continue
        found.append({"amount_per_share": choice[0], "record_date": record.isoformat(),
                      "pay_date": pay.isoformat(), "excerpt": excerpt if source in (scope, sentence)
                      else (source[:300] + " … " + sentence[:300])})
    return found, skipped


def split_factor(splits, ex_date):
    """Product of split ratios after an ex-date (Yahoo restates earlier amounts by it)."""
    factor = 1.0
    for split in splits or []:
        if split["date"] > ex_date:
            factor *= float(split["ratio"])
    return factor


def _candidates(row, declared, splits):
    """Declarations agreeing with one indexed dividend, grouped by what they state."""
    ex_day = dt.date.fromisoformat(row["ex_date"])
    restated = row["amount_per_share"] * split_factor(splits, row["ex_date"])
    candidates = {}
    for position, item in enumerate(declared):
        record = dt.date.fromisoformat(item["record_date"])
        # Yahoo rounds amounts to three decimals ($0.1425 is indexed as $0.143): a
        # difference of exactly half a tenth of a cent agrees, whatever binary
        # floating point makes of it.
        if (0 <= (record - ex_day).days <= MAX_RECORD_AFTER_EX_DAYS
                and abs(item["amount_per_share"] - restated) <= AMOUNT_TOLERANCE + FLOAT_SLACK):
            key = (item["record_date"], item["pay_date"], item["amount_per_share"])
            candidates.setdefault(key, []).append(position)
    return candidates


def match_events(index_records, declared, start, end, splits=None, coverage_end=None):
    """Pair each indexed ex-date in (start, end] with declarations.

    A declaration pairs with an indexed dividend when the split-restated amount
    agrees within half a tenth of a cent and its record date is the ex-date or
    at most four days later (T+1 settlement makes them equal on business days).
    A declaration that pairs with no indexed dividend at all, and whose record
    date could put its ex-date in the window while the index already covered
    that record date, is reported as unindexed: the index would miss a cash flow.
    """
    events, unmatched, conflicts, used = [], [], [], set()
    for row in index_records:
        candidates = _candidates(row, declared, splits)
        for positions in candidates.values():
            used.update(positions)
        if not (start < row["ex_date"] <= end):
            continue
        if len(candidates) == 1:
            (record_date, pay_date, amount), positions = next(iter(candidates.items()))
            events.append({"ex_date": row["ex_date"], "record_date": record_date, "pay_date": pay_date,
                           "amount_per_share": amount, "index_amount_per_share": row["amount_per_share"],
                           "declarations": len(positions)})
        elif not candidates:
            unmatched.append({"ex_date": row["ex_date"], "amount_per_share": row["amount_per_share"]})
        else:
            conflicts.append({"ex_date": row["ex_date"], "amount_per_share": row["amount_per_share"],
                              "declared": sorted(list(k) for k in candidates)})
    late_end = (dt.date.fromisoformat(end) + dt.timedelta(days=MAX_RECORD_AFTER_EX_DAYS)).isoformat()
    if coverage_end:
        late_end = min(late_end, coverage_end)
    unindexed = sorted({(d["record_date"], d["pay_date"], d["amount_per_share"])
                        for i, d in enumerate(declared)
                        if i not in used and start < d["record_date"] <= late_end})
    return {"events": events, "unmatched": unmatched, "conflicts": conflicts,
            "unindexed": [list(item) for item in unindexed],
            "complete": not unmatched and not conflicts and not unindexed}
