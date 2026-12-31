class FakeVault:
    CRED_TYPE_GENERIC = 1
    CRED_PERSIST_LOCAL_MACHINE = 2

    def __init__(self):
        self.values = {}

    def CredWrite(self, item, flags):
        self.values[item['TargetName']] = item.copy()

    def CredRead(self, ref, kind, flags):
        return self.values[ref]

    def CredDelete(self, ref, kind, flags):
        self.values.pop(ref, None)
