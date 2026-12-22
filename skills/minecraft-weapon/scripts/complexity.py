"""Count the full editable model, independently of visibility and comparison filters."""
from collections import Counter, defaultdict
import re

from inspect_asset import hierarchy


def budget(target=None, maximum=None):
    for value in (target, maximum):
        if value is not None and (type(value) is not int or value <= 0):
            raise ValueError('方块目标和上限必须为正整数')
    if target and maximum and target > maximum:
        raise ValueError('方块目标不能超过上限')
    return dict(target=target, maximum=maximum)


def breakdown(model, limits=None):
    limits = budget(**(limits or {}))
    groups, elements, parents, order = hierarchy(model)
    counts = Counter()
    direct = defaultdict(list)
    for uid, e in elements.items():
        if e.get('type', 'cube') == 'cube':
            counts[parents[uid]] += 1
            direct[parents[uid]].append(e)
    children = defaultdict(list)
    for uid in reversed(order):
        if counts[uid]:
            parent = parents[uid]
            counts[parent] += counts[uid]
            children[parent].append(uid)
    # Ignore wrapper groups. Keep a disjoint partition even with loose cubes.
    total = counts[None]
    rows = []
    pending = [None]
    while pending:
        root = pending.pop()
        if direct[root]:
            rows.append((groups[root]['name'] if root else '(root)', len(direct[root])))
        for k in children[root]:
            if counts[k] > total*.85 and children[k]:
                pending.append(k)
            else:
                rows.append((groups[k]['name'], counts[k]))
    parts = [dict(group=name, cubes=n, percent=round(100*n/total, 1))
             for name, n in sorted(rows, key=lambda pair: -pair[1])]
    notes = []
    over = bool(limits['maximum'] and total > limits['maximum'])
    if over:
        notes.append(f"全工程 {total} 块，超过上限 {limits['maximum']}，请合并外形相近的分段后再出稿")
    elif limits['target'] and total > limits['target']:
        notes.append(f"全工程 {total} 块，高于目标 {limits['target']}，复核用量最大的部件并说明保留理由")

    # Heuristics in local coordinates. A flag requests a visual check only.
    flags = []
    for uid, boxes in direct.items():
        label = groups[uid]['name'] if uid else '(root)'
        rotations = [tuple(round(a % 180, 2) for a in e.get('rotation', (0, 0, 0))) for e in boxes]
        if re.search(r'导轨|皮卡汀尼|(?:^|[_ .-])rail(?:$|[_ .-])|picatinny', label, re.I):
            if not any(abs(v % 90 - 45) < .1 for angles in rotations for v in angles):
                flags.append((label, '检查导轨截面，组内未见局部 45° 斜面'))
        if len(boxes) >= 24 and len(set(rotations)) >= 20:
            flags.append((label, '方向变化密集，斜看外缘能否合并为长斜面'))
        # Co-located sets of strips with repeated angular spacing around Z.
        stations = defaultdict(set)
        for e, (x, y, z) in zip(boxes, rotations):
            if x or y:
                continue
            a, b = e['from'], e['to']
            key = (round((a[2]+b[2])/2, 3), round(abs(a[0]-b[0]), 3), round(abs(a[1]-b[1]), 3))
            stations[key].add(z)
        if any(len(angles) > 4 for angles in stations.values()):
            flags.append((label, '同截面密集旋转条，比较八面简化版与当前版本'))
    for issue, n in Counter(reason for _, reason in flags).items():
        names = [name for name, reason in flags if reason == issue]
        notes.append(f"{issue}（{'、'.join(names[:3])}，共 {n} 组）")
    return dict(cubes=total, **limits, over_maximum=over, parts=parts, notes=notes)
