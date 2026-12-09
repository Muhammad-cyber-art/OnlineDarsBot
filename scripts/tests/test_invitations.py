import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'bot'))
from invitations import parse_invitation,extract_access_key,share_text

TOKEN='a'*32
PAYLOAD='join_1_'+TOKEN+'_'+'b'*16

class InvitationParsingTests(unittest.TestCase):
    def test_smart_link_and_forwarded_message_need_no_key(self):
        data=parse_invitation('Lesson\nDarsga kirish: https://t.me/test_bot?start='+PAYLOAD)
        self.assertEqual(data,{'payload':PAYLOAD})
    def test_old_message_extracts_both_link_and_key(self):
        data=parse_invitation('Darsga kirish: https://t.me/test_bot?start=join_'+TOKEN+'\nAccessKey: OLD_key-12')
        self.assertEqual(data,{'payload':'join_'+TOKEN,'key':'OLD_key-12'})
    def test_standalone_key_message_and_raw_payload(self):
        self.assertEqual(extract_access_key('AccessKey: OLD_key-12'),'OLD_key-12')
        self.assertEqual(parse_invitation(PAYLOAD),{'payload':PAYLOAD})
    def test_default_share_text_does_not_include_manual_key(self):
        text=share_text({'room_title':'Lesson','deep_link':'https://t.me/test_bot?start='+PAYLOAD,'key':'PRIVATE_BACKUP_KEY'})
        self.assertNotIn('PRIVATE_BACKUP_KEY',text)
