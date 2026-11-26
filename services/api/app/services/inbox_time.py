"""Compare only explicitly comparable boundaries, without resolving a calendar deadline."""
import re
from datetime import datetime, timedelta


def boundary(raw):
    raw = raw.strip()
    week = re.fullmatch(r'(?:本周|本星期)([一二三四五六日天])\s*(上午|下午|晚上)?\s*(\d{1,2})(?:[:：](\d{2})|\s*[点时](?:(\d{1,2})分)?)\s*(?:之?[前后])?', raw)
    if week:
        day, period, hour, minute, minutes = week.groups()
        hour, minute = int(hour), int(minute or minutes or 0)
        if hour > 23 or minute > 59 or (period and not 1 <= hour <= 12):
            return None
        if period in ('下午', '晚上') and hour != 12:
            hour += 12
        return 'this_week', ('一二三四五六日'.index(day.replace('天', '日')) * 24 + hour) * 60 + minute
    try:
        instant = datetime.fromisoformat(re.sub(r'(?:之?[前后])$', '', raw).strip())
    except ValueError:
        return None
    return ('instant', instant) if instant.tzinfo else None


def date_excluded(fact):
    return (fact.clarification or {}).get('state') == 'none_applicable'


def question_answer(edge, items):
    if edge.relation == 'questions' and edge.state == 'accepted' and items[edge.from_id].state == 'accepted':
        return (items[edge.from_id].clarification or {}).get('answers', {}).get(str(edge.id))
    return None


def open_question(edge, items):
    return (edge.relation == 'questions' and edge.state != 'rejected'
            and items[edge.from_id].state != 'rejected' and not question_answer(edge, items))


def window_issue(task_id, items, links):
    bounds = []
    for edge in links:
        if edge.to_id != task_id or edge.relation != 'applies_to' or edge.state == 'rejected':
            continue
        fact = items[edge.from_id]
        if date_excluded(fact):
            continue
        time = fact.proposal.get('time', {})
        if (fact.state != 'rejected' and time.get('strength') == 'mandatory'
                and time.get('bound') in ('lower', 'upper') and time.get('role') != 'start'):
            bounds.append((edge, fact, time))
    uncertain = {edge.to_id for edge in links if open_question(edge, items)}
    potential = None
    for low, lf, lt in bounds:
        if lt['bound'] != 'lower':
            continue
        for high, hf, ht in bounds:
            if ht['bound'] != 'upper':
                continue
            members = {'link_ids': [str(low.id), str(high.id)], 'fact_ids': [str(lf.id), str(hf.id)]}
            a, b = boundary(lt['raw']), boundary(ht['raw'])
            if (not a or not b or a[0] != b[0] or lt.get('timezone_raw') != ht.get('timezone_raw')
                    or lt.get('reference_raw') != ht.get('reference_raw') or lt['tense'] != ht['tense']
                    or lt['tense'] != 'current' or uncertain.intersection((task_id, lf.id, hf.id))):
                potential = {'severity': 'potential', **members}
                continue
            if a[1] < b[1] or (a[1] == b[1] and lt['inclusive'] is True and ht['inclusive'] is True):
                continue
            firm = all(r.state == 'accepted' for r in (low, high, lf, hf))
            if firm and (a[1] > b[1] or lt['inclusive'] is False or ht['inclusive'] is False):
                return {'severity': 'hard', **members}
            potential = {'severity': 'potential', **members}
    return potential


def permits_confirmation(time, instant, zone, reference):
    """Check comparable stated boundaries against a human-entered instant."""
    value = boundary(time['raw'])
    if not value:
        return True
    kind, limit = value
    if kind == 'this_week':
        if reference is None:
            return False
        local = reference.astimezone(zone)
        monday = local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=local.weekday())
        limit = monday + timedelta(minutes=limit)
    if instant == limit:
        return time['inclusive'] is not False
    return instant < limit if time['bound'] == 'upper' else instant > limit


def precision_only(time):
    return (time['role'] == 'deadline' and time['tense'] == 'current' and time['form'] in ('relative', 'absolute')
            and time['bound'] in ('point', 'upper') and time['precision'] in ('day', 'unknown')
            and bool(re.fullmatch(r'(?:(?:本|这|下)?(?:周|星期)[一二三四五六日天]|今天|明天|后天|'
                                  r'\d{4}-\d{2}-\d{2}|(?:\d{4}年)?\d{1,2}月\d{1,2}[日号])(?:之?前)?',
                                  time['raw'].strip())))
