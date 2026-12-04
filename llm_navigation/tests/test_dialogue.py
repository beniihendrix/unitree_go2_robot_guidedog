import unittest
from llm_navigation.llm_node import parse_response, resolve, VALID_DESTINATIONS

class DialogueTests(unittest.TestCase):
    def test_all_destinations(self):
        for name in VALID_DESTINATIONS:
            self.assertEqual(parse_response('COMMAND GOTO '+name), ('command',name))
    def test_invalid(self):
        for s in ['COMMAND GOTO garage','COMMAND GOTO kitchen\nCOMMAND GOTO office','x=1 y=2','CONFIRM GOTO unknown']:
            self.assertEqual(parse_response(s), ('invalid',None))
    def test_confirm(self):
        self.assertEqual(resolve('cook', lambda _: 'CONFIRM GOTO kitchen',lambda _: 'yes',lambda _:None),'kitchen')
    def test_cancel(self):
        self.assertIsNone(resolve('somewhere',lambda _: 'CLARIFICATION QUESTION',lambda _:'cancel',lambda _:None))
    def test_clarify(self):
        responses=iter(['CLARIFICATION QUESTION','COMMAND GOTO office'])
        self.assertEqual(resolve('somewhere',lambda _:next(responses),lambda _:'office',lambda _:None),'office')
    def test_bounded_confirmations(self):
        self.assertIsNone(resolve('somewhere',lambda _:'CONFIRM GOTO office',lambda _:'no',lambda _:None))

if __name__ == '__main__': unittest.main()
