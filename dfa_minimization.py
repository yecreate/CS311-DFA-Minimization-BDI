from collections import deque

MASK64 = (1 << 64) - 1

PAPER_RULE = "paper"
CORRECTED_RULE = "corrected"


def _scramble(value):
    value &= MASK64
    value ^= value >> 33
    value = (value * 0xFF51AFD7ED558CCD) & MASK64
    value ^= value >> 33
    value = (value * 0xC4CEB9FE1A85EC53) & MASK64
    value ^= value >> 33
    return value & MASK64


def _xor_hash_of_codes(codes):
    value = 0
    for position, code in enumerate(codes):
        value ^= _scramble(((position + 1) << 48) ^ code)
    return value & MASK64


class DFA:
    def __init__(self, states, alphabet, transitions, start, accepting):
        self.states = list(states)
        self.alphabet = list(alphabet)
        self.transitions = {}
        for state in self.states:
            row = transitions.get(state, {})
            self.transitions[state] = {letter: row[letter] for letter in self.alphabet if letter in row}
        self.start = start
        self.accepting = {state for state in accepting if state in self.transitions}
        self.index = {state: position for position, state in enumerate(self.states)}

    def copy(self):
        return DFA(self.states, self.alphabet, self.transitions, self.start, self.accepting)

    def state_count(self):
        return len(self.states)

    def transition_count(self):
        return sum(len(self.transitions[state]) for state in self.states)

    def is_complete(self):
        for state in self.states:
            row = self.transitions[state]
            for letter in self.alphabet:
                if letter not in row:
                    return False
        return True

    def fresh_state_name(self, prefix="dead"):
        candidate = prefix
        counter = 0
        while candidate in self.transitions:
            counter += 1
            candidate = prefix + str(counter)
        return candidate

    def complete(self, sink_name=None):
        if self.is_complete():
            return self.copy()
        sink = sink_name if sink_name is not None else self.fresh_state_name()
        states = list(self.states)
        if sink not in states:
            states.append(sink)
        transitions = {state: dict(self.transitions[state]) for state in self.states}
        transitions[sink] = {}
        for state in states:
            row = transitions[state]
            for letter in self.alphabet:
                if letter not in row:
                    row[letter] = sink
        return DFA(states, self.alphabet, transitions, self.start, self.accepting)

    def step(self, state, letter):
        return self.transitions.get(state, {}).get(letter)

    def run(self, word):
        current = self.start
        for letter in word:
            current = self.step(current, letter)
            if current is None:
                return None
        return current

    def accepts(self, word):
        final = self.run(word)
        return final is not None and final in self.accepting

    def reachable_states(self):
        seen = {self.start}
        queue = deque([self.start])
        while queue:
            current = queue.popleft()
            for letter in self.alphabet:
                target = self.step(current, letter)
                if target is not None and target not in seen:
                    seen.add(target)
                    queue.append(target)
        return seen

    def describe(self):
        lines = ["states: " + str(len(self.states)), "alphabet: " + "".join(self.alphabet)]
        lines.append("start: " + str(self.start))
        ordered = sorted(self.accepting, key=lambda state: self.index.get(state, 0))
        lines.append("accepting: " + ", ".join(str(state) for state in ordered))
        for state in self.states:
            row = self.transitions[state]
            cells = []
            for letter in self.alphabet:
                cells.append(letter + "->" + str(row.get(letter, "-")))
            lines.append(str(state) + ": " + " ".join(cells))
        return "\n".join(lines)


class BackwardDepthInformation:
    def __init__(self, dfa, accepting_states, depth, symbol, rule=PAPER_RULE):
        self.dfa = dfa
        self.accepting_states = list(accepting_states)
        self.depth = depth
        self.symbol = symbol
        self.rule = rule
        self.symbol_index = {letter: position for position, letter in enumerate(dfa.alphabet)}
        self._keys = {}
        self._hashes = {}

    def depth_to(self, state, accepting_state):
        if self.rule == CORRECTED_RULE:
            return self.depth.get(state, -1)
        return self.depth.get((state, accepting_state), -1)

    def symbol_to(self, state, accepting_state):
        if self.rule == CORRECTED_RULE:
            return None
        return self.symbol.get((state, accepting_state))

    def entry(self, state, accepting_state):
        return (self.depth_to(state, accepting_state), self.symbol_to(state, accepting_state))

    def key(self, state):
        cached = self._keys.get(state)
        if cached is not None:
            return cached
        flag = 1 if state in self.dfa.accepting else 0
        if self.rule == CORRECTED_RULE:
            cached = (flag, self.depth.get(state, -1))
        else:
            entries = []
            for accepting_state in self.accepting_states:
                depth, letter = self.entry(state, accepting_state)
                letter_index = -1 if letter is None else self.symbol_index[letter]
                entries.append((depth, letter_index, flag))
            cached = tuple(entries)
        self._keys[state] = cached
        return cached

    def hash_value(self, state):
        cached = self._hashes.get(state)
        if cached is not None:
            return cached
        codes = []
        for position, entry in enumerate(self.key(state)):
            if isinstance(entry, tuple):
                depth, letter_index, flag = entry
                codes.append(((position + 1) << 40) ^ ((letter_index + 2) << 24) ^ ((depth + 2) << 4) ^ (flag + 1))
            else:
                codes.append(((position + 1) << 40) ^ ((entry + 2) << 4))
        cached = _xor_hash_of_codes(codes)
        self._hashes[state] = cached
        return cached


class MinimizationTrace:
    def __init__(self):
        self.rule = PAPER_RULE
        self.complete_state_count = 0
        self.accepting_state_count = 0
        self.coarse_blocks = []
        self.final_blocks = []
        self.coarse_collisions = 0
        self.refinement_collisions = 0
        self.refinement_rounds = 0
        self.blocks_after_coarse = 0
        self.blocks_after_refinement = 0

    def singleton_share_after_coarse(self):
        if not self.coarse_blocks:
            return 0.0
        inside = sum(len(block) for block in self.coarse_blocks if len(block) == 1)
        return inside / float(self.complete_state_count)

    def summary(self):
        return {
            "rule": self.rule,
            "states": self.complete_state_count,
            "accepting_states": self.accepting_state_count,
            "blocks_after_coarse": self.blocks_after_coarse,
            "blocks_after_refinement": self.blocks_after_refinement,
            "refinement_rounds": self.refinement_rounds,
            "coarse_collisions": self.coarse_collisions,
            "refinement_collisions": self.refinement_collisions,
            "singleton_share_after_coarse": round(self.singleton_share_after_coarse(), 4),
        }


def reversal_adjacency(dfa):
    adjacency = {}
    for state in dfa.states:
        adjacency[state] = {letter: [] for letter in dfa.alphabet}
    for state in dfa.states:
        row = dfa.transitions[state]
        for letter in dfa.alphabet:
            target = row.get(letter)
            if target is not None and target in adjacency:
                adjacency[target][letter].append(state)
    return adjacency


def build_backward_depth_information(dfa, accepting_subset=None, rule=PAPER_RULE):
    complete = dfa if dfa.is_complete() else dfa.complete()
    adjacency = reversal_adjacency(complete)
    if accepting_subset is None:
        accepting_states = [state for state in complete.states if state in complete.accepting]
    else:
        wanted = set(accepting_subset)
        accepting_states = [state for state in complete.states if state in wanted]
    if rule == CORRECTED_RULE:
        nearest = {}
        queue = deque()
        for accepting_state in accepting_states:
            nearest[accepting_state] = 0
            queue.append(accepting_state)
        while queue:
            current = queue.popleft()
            for letter in complete.alphabet:
                for predecessor in adjacency[current][letter]:
                    if predecessor not in nearest:
                        nearest[predecessor] = nearest[current] + 1
                        queue.append(predecessor)
        return BackwardDepthInformation(complete, accepting_states, nearest, None, rule)
    depth = {}
    symbol = {}
    for accepting_state in accepting_states:
        depth[(accepting_state, accepting_state)] = 0
        symbol[(accepting_state, accepting_state)] = None
        queue = deque([accepting_state])
        while queue:
            current = queue.popleft()
            for letter in complete.alphabet:
                for predecessor in adjacency[current][letter]:
                    pair = (predecessor, accepting_state)
                    if pair not in depth:
                        depth[pair] = depth[(current, accepting_state)] + 1
                        symbol[pair] = letter
                        queue.append(predecessor)
    return BackwardDepthInformation(complete, accepting_states, depth, symbol, rule)


def _order_blocks(dfa, blocks):
    ordered = []
    for block in blocks:
        if block:
            ordered.append(sorted(block, key=dfa.index.get))
    ordered.sort(key=lambda block: (dfa.index[block[0]], len(block)))
    return ordered


def _block_of_map(blocks):
    mapping = {}
    for position, block in enumerate(blocks):
        for state in block:
            mapping[state] = position
    return mapping


def coarse_partition(dfa, backward_depth=None, trace=None):
    if backward_depth is None:
        backward_depth = build_backward_depth_information(dfa)
    complete = backward_depth.dfa
    table_size = max(len(complete.states), 1)
    slots = {}
    for state in complete.states:
        slots.setdefault(backward_depth.hash_value(state) % table_size, []).append(state)
    blocks = []
    collisions = 0
    for slot_index in sorted(slots):
        states = slots[slot_index]
        if len(states) == 1:
            blocks.append(states)
            continue
        groups = {}
        for state in states:
            groups.setdefault(backward_depth.key(state), []).append(state)
        collisions += len(groups) - 1
        blocks.extend(groups.values())
    blocks = _order_blocks(complete, blocks)
    if trace is not None:
        trace.rule = backward_depth.rule
        trace.complete_state_count = len(complete.states)
        trace.accepting_state_count = len(backward_depth.accepting_states)
        trace.coarse_blocks = [list(block) for block in blocks]
        trace.blocks_after_coarse = len(blocks)
        trace.coarse_collisions = collisions
    return blocks


def refine_by_hash_table(dfa, blocks, trace=None):
    complete = dfa if dfa.is_complete() else dfa.complete()
    table_size = max(len(complete.states), 1)
    current = _order_blocks(complete, [list(block) for block in blocks])
    rounds = 0
    collisions = 0
    while True:
        block_of = _block_of_map(current)
        vectors = {}
        for state in complete.states:
            row = complete.transitions[state]
            vectors[state] = tuple(block_of[row[letter]] for letter in complete.alphabet)
        refined = []
        for block in current:
            if len(block) == 1:
                refined.append(block)
                continue
            slots = {}
            for state in block:
                codes = []
                for position, target in enumerate(vectors[state]):
                    codes.append(((position + 1) << 24) ^ (target + 2))
                slots.setdefault(_xor_hash_of_codes(codes) % table_size, []).append(state)
            for slot_index in sorted(slots):
                states = slots[slot_index]
                if len(states) == 1:
                    refined.append(states)
                    continue
                groups = {}
                for state in states:
                    groups.setdefault(vectors[state], []).append(state)
                collisions += len(groups) - 1
                refined.extend(groups.values())
        refined = _order_blocks(complete, refined)
        grew = len(refined) > len(current)
        if grew:
            rounds += 1
        current = refined
        if not grew:
            break
    if trace is not None:
        trace.complete_state_count = len(complete.states)
        trace.final_blocks = [list(block) for block in current]
        trace.blocks_after_refinement = len(current)
        trace.refinement_rounds = rounds
        trace.refinement_collisions = collisions
    return current


def block_names(blocks):
    names = {}
    for block in blocks:
        label = "+".join(str(state) for state in block)
        for state in block:
            names[state] = label
    return names


def build_minimal_dfa(dfa, blocks):
    complete = dfa if dfa.is_complete() else dfa.complete()
    names = block_names(blocks)
    block_of = _block_of_map(blocks)
    label_of_block = [names[block[0]] for block in blocks]
    states = list(label_of_block)
    transitions = {}
    for position, block in enumerate(blocks):
        representative = block[0]
        row = complete.transitions[representative]
        transitions[label_of_block[position]] = {
            letter: label_of_block[block_of[row[letter]]] for letter in complete.alphabet
        }
    accepting = {label_of_block[block_of[state]] for state in complete.states if state in complete.accepting}
    return DFA(states, complete.alphabet, transitions, label_of_block[block_of[complete.start]], accepting)


def minimize(dfa, rule=PAPER_RULE):
    result, _ = minimize_with_trace(dfa, rule)
    return result


def minimize_with_trace(dfa, rule=PAPER_RULE):
    trace = MinimizationTrace()
    backward_depth = build_backward_depth_information(dfa, None, rule)
    coarse = coarse_partition(dfa, backward_depth, trace)
    final = refine_by_hash_table(backward_depth.dfa, coarse, trace)
    trace.rule = rule
    return build_minimal_dfa(backward_depth.dfa, final), trace


def paper_example():
    alphabet = ["a", "b", "c", "d", "e", "f", "g", "h"]
    rows = {
        0: "1 0 0 0 2 0 0 0",
        1: "1 3 0 0 2 0 0 0",
        2: "1 0 0 0 2 4 0 0",
        3: "5 3 6 3 7 3 3 3",
        4: "8 4 4 4 9 4 10 4",
        5: "5 3 6 3 7 3 3 3",
        6: "5 3 6 11 7 3 3 3",
        7: "5 3 6 3 7 12 3 3",
        8: "8 12 4 4 9 4 10 4",
        9: "8 4 4 4 9 4 10 4",
        10: "8 4 4 4 9 4 10 13",
        11: "5 3 6 3 7 3 3 3",
        12: "14 12 15 12 16 12 17 12",
        13: "8 4 4 4 9 4 10 4",
        14: "14 12 15 12 16 12 17 12",
        15: "14 12 15 12 18 12 17 12",
        16: "14 12 15 12 16 12 17 12",
        17: "14 12 15 12 16 12 17 19",
        18: "14 12 15 12 16 12 17 12",
        19: "14 12 15 12 16 12 17 12",
    }
    transitions = {}
    for state, row in rows.items():
        targets = [int(token) for token in row.split()]
        transitions[state] = {alphabet[position]: targets[position] for position in range(len(alphabet))}
    return DFA(list(rows.keys()), alphabet, transitions, 0, [11, 13, 18, 19])


def counterexample_dfa():
    alphabet = ["a", "b"]
    transitions = {
        0: {"a": 3, "b": 4},
        1: {"a": 2, "b": 2},
        2: {"a": 3, "b": 4},
        3: {"a": 4, "b": 4},
        4: {"a": 3, "b": 2},
    }
    return DFA([0, 1, 2, 3, 4], alphabet, transitions, 0, [0, 1])


def _print_backward_depth_table(dfa, rule=PAPER_RULE):
    backward_depth = build_backward_depth_information(dfa, None, rule)
    header = "state  accepting  "
    for accepting_state in backward_depth.accepting_states:
        header += "to " + str(accepting_state) + "       "
    print(header)
    for state in dfa.states:
        line = str(state).ljust(6) + str(1 if state in dfa.accepting else 0).ljust(11)
        for accepting_state in backward_depth.accepting_states:
            depth = backward_depth.depth_to(state, accepting_state)
            letter = backward_depth.symbol_to(state, accepting_state)
            cell = str(depth) + ("" if letter is None else "," + letter)
            line += cell.ljust(10)
        print(line)
    return backward_depth


def _show_blocks(title, blocks):
    print(title + " (" + str(len(blocks)) + " blocks)")
    for position, block in enumerate(blocks):
        print("  block " + str(position) + ": {" + ", ".join(str(state) for state in block) + "}")


def main():
    dfa = paper_example()
    print("Paper example: regular expressions (ab.*cd, ef.*gh), 20 states, alphabet abcdefgh")
    print("accepting states: " + ", ".join(str(state) for state in sorted(dfa.accepting)))
    print("")
    print("Backward depth information, one column per accepting state")
    _print_backward_depth_table(dfa)
    print("")
    backward_depth = build_backward_depth_information(dfa)
    coarse = coarse_partition(dfa, backward_depth)
    _show_blocks("Coarse partition from the full backward depth information", coarse)
    print("")
    final = refine_by_hash_table(dfa, coarse)
    _show_blocks("Blocks after hash table refinement", final)
    minimal = build_minimal_dfa(dfa, final)
    print("")
    print("Minimal DFA: " + str(minimal.state_count()) + " states")
    print(minimal.describe())
    print("")
    single = build_backward_depth_information(dfa, [19])
    single_coarse = coarse_partition(dfa, single)
    _show_blocks("Coarse partition from accepting state 19 only", single_coarse)
    single_final = refine_by_hash_table(dfa, single_coarse)
    _show_blocks("Blocks after refinement of that coarse partition", single_final)
    print("")
    print("Counterexample for the coarse partition rule, five states, alphabet ab")
    small = counterexample_dfa()
    print(small.describe())
    paper_result, paper_trace = minimize_with_trace(small, PAPER_RULE)
    corrected_result, corrected_trace = minimize_with_trace(small, CORRECTED_RULE)
    print("paper rule      : " + str(paper_result.state_count()) + " states")
    print("corrected rule  : " + str(corrected_result.state_count()) + " states")
    print("states 0 and 1 are equivalent, both accept and both send every letter into {2, 3, 4}")


if __name__ == "__main__":
    main()
