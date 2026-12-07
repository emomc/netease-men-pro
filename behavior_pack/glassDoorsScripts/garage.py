# -*- coding: utf-8 -*-
from .common import FACING, OPEN, POWERED, PART, LEFT, BLOCKS, add


class GarageDoorsMixin(object):
    GARAGE_LIMIT = 256

    def garage_offsets(self, facing):
        left = LEFT[facing]
        return [(left[0] * side, y, left[2] * side) for side in (-1, 0, 1) for y in (-1, 0, 1)
                if side or y]

    def garage_group(self, pair, dim):
        info, root, parts = pair
        facing = parts[0][1].get(FACING, 0)
        seen, queue, result = set([root]), [root], []
        offsets = self.garage_offsets(facing)
        while queue:
            pos = queue.pop()
            if self.name(pos, dim) != info["block"]:
                continue
            data = self.get_states(pos, dim)
            if data.get(FACING) != facing:
                continue
            result.append((info, pos, [(pos, data)]))
            # Refuse oversized assemblies as a whole, never open a partial slice.
            if len(result) > self.GARAGE_LIMIT:
                return []
            for offset in offsets:
                neighbor = add(pos, offset)
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
        return sorted(result, key=lambda leaf: leaf[1])

    def place_garage(self, player, item, info, target, dim, facing):
        data = {FACING: facing, OPEN: 0, POWERED: 0, PART: 2}
        connected = {}
        chosen = False
        for offset in self.garage_offsets(facing):
            neighbor = self.pair(add(target, offset), dim)
            if neighbor and neighbor[0]["block"] == info["block"] and neighbor[2][0][1].get(FACING) == facing:
                group = self.garage_group(neighbor, dim)
                if not group:
                    return
                connected.update((leaf[1], leaf[2][0][1]) for leaf in group)
                if len(connected) >= self.GARAGE_LIMIT:
                    return
                if not chosen:
                    data[OPEN] = int(bool(neighbor[2][0][1].get(OPEN, 0)))
                    data[POWERED] = int(bool(neighbor[2][0][1].get(POWERED, 0)))
                    chosen = True
        writes = [(target, info["block"], data)]
        for pos, old in sorted(connected.items()):
            updated = dict(old)
            updated.update({OPEN: data[OPEN], POWERED: data[POWERED]})
            writes.append((pos, info["block"], updated))
        if self.transact(writes, player, item, dim):
            self.mark_placed(player, target, dim)
            self.recent_drops.pop((dim,) + target, None)
            self.pending_neighbors.add((dim,) + target)
            self.pending_power.setdefault((dim,) + target, None)

    def refresh_garage(self, pair, dim):
        group = self.garage_group(pair, dim)
        if not group:
            return
        info = pair[0]
        for _, pos, parts in group:
            facing = parts[0][1].get(FACING)

            def connected(offset):
                neighbor = add(pos, offset)
                return self.name(neighbor, dim) == info["block"] and self.get_states(neighbor, dim).get(FACING) == facing

            above, below = connected((0, 1, 0)), connected((0, -1, 0))
            part = 1 if above and below else 0 if above else 2
            if parts[0][1].get(PART) != part:
                if not self.set_pair(info, parts, dim, {PART: part}):
                    self.pending_neighbors.add((dim,) + pos)
            self.pending_power.setdefault((dim,) + pos, None)
        return set((dim,) + leaf[1] for leaf in group)

    def remove_garage(self, key, info, player):
        dim, pos = key[0], key[1:]
        self.drop(info, pos, dim, player)
        for offset in [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
                       if x or y or z]:
            neighbor = add(pos, offset)
            if self.name(neighbor, dim) == info["block"]:
                self.pending_neighbors.add((dim,) + neighbor)
                self.pending_power.setdefault((dim,) + neighbor, None)
