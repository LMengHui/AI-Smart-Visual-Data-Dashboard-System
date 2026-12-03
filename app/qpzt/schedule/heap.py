class MinHeap:
    def __init__(self):
        self.items = []

    def __len__(self):
        return len(self.items)

    def push(self, priority, value):
        self.items.append((priority, value))
        self._bubble(len(self.items) - 1)

    def peek(self):
        return self.items[0] if self.items else None

    def pop(self):
        if not self.items:
            return None
        top = self.items[0]
        tail = self.items.pop()
        if self.items:
            self.items[0] = tail
            self._sink(0)
        return top

    def rebuild(self, pairs):
        self.items = list(pairs)
        for index in range(len(self.items) // 2, -1, -1):
            self._sink(index)

    def _bubble(self, index):
        while index > 0:
            parent = (index - 1) // 2
            if self.items[parent][0] <= self.items[index][0]:
                break
            self.items[parent], self.items[index] = self.items[index], self.items[parent]
            index = parent

    def _sink(self, index):
        size = len(self.items)
        while True:
            left = index * 2 + 1
            right = left + 1
            smallest = index
            if left < size and self.items[left][0] < self.items[smallest][0]:
                smallest = left
            if right < size and self.items[right][0] < self.items[smallest][0]:
                smallest = right
            if smallest == index:
                break
            self.items[index], self.items[smallest] = self.items[smallest], self.items[index]
            index = smallest

    def drain_until(self, limit):
        result = []
        while self.items and self.items[0][0] <= limit:
            result.append(self.pop()[1])
        return result

    def listing(self):
        return [value for _, value in sorted(self.items, key=lambda pair: pair[0])]
