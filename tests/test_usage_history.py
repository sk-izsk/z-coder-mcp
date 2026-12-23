"""Phase 6: run-out forecast, which provider has room, daily totals and the daily summary."""
from datetime import datetime,timedelta,timezone
import json
from types import SimpleNamespace
import unittest
import uuid

from companion.catalog import Catalog,Source
from companion.events import EventPump,EventStore
from companion.telemetry import tokens,week
from companion.usage_collector import forecast,suggestion
from tests.test_dependable import Temp

NOW=datetime(2026,6,10,21,0,tzinfo=timezone.utc).astimezone()


class ForecastTests(unittest.TestCase):
    def test_pace(self):
        window=lambda used,left,length=18000:{'usedPercent':used,'windowSeconds':length,'resetsAt':(NOW+timedelta(seconds=left)).isoformat()}
        late=forecast(window(80,9000),NOW);self.assertEqual(late['pace'],'runs_out')
        self.assertAlmostEqual((datetime.fromisoformat(late['runsOutAt'])-NOW).total_seconds(),2250,delta=1)
        self.assertEqual(forecast(window(40,9000),NOW),{'pace':'lasts'});self.assertEqual(forecast(window(100,9000),NOW),{'pace':'used_up'})
        for unknown in (window(4,9000),window(50,17900),window(50,-5),window(None,9000),window(50,9000,None),{},{'usedPercent':50,'windowSeconds':1,'resetsAt':'soon'}):self.assertEqual(forecast(unknown,NOW),{})
    def test_only_suggests_when_one_is_low_and_the_other_has_room(self):
        account=lambda provider,*left,stale=False:{'provider':provider,'stale':stale,'windows':[{'remainingPercent':n} for n in left]}
        self.assertEqual(suggestion([account('claude',60,8),account('codex',82,64)]),'Claude has 8% left. Codex has more room, with 64% left.')
        for quiet in ([account('claude',50),account('codex',90)],[account('claude',8),account('codex',30)],[account('claude',8)],[account('claude',8),account('codex',90,stale=True)],[]):self.assertIsNone(suggestion(quiet))


class HistoryTests(Temp):
    def setUp(self):super().setUp();self.catalog=Catalog(self.root/'c.sqlite','mac')
    def ingest(self,provider,rows,folder,sid=None):
        sid=sid or str(uuid.uuid4());path=self.root/(sid+'.jsonl')
        if provider=='codex' and not path.exists():rows=[{'type':'session_meta','payload':{'id':sid}},*rows]
        with path.open('a') as handle:handle.writelines(json.dumps({**r,**({'sessionId':sid,'uuid':str(uuid.uuid4())} if provider=='claude' else {})})+'\n' for r in rows)
        self.catalog.ingest(Source(provider,sid,path,folder,'T',model='gpt-5.5-codex' if provider=='codex' else ''));return sid
    def test_a_week_by_day_project_and_model(self):
        at=lambda days,hours=0:(NOW-timedelta(days=days,hours=hours)).astimezone(timezone.utc).isoformat().replace('+00:00','Z')
        claude=lambda i,n,when:{'type':'assistant','timestamp':when,'message':{'role':'assistant','id':i,'model':'claude-opus-5-6','content':'x','usage':{'input_tokens':n,'output_tokens':0,'cache_read_input_tokens':0,'cache_creation_input_tokens':0}}}
        codex=lambda total,last,when:{'type':'event_msg','timestamp':when,'payload':{'type':'token_count','info':{'total_token_usage':{'total_tokens':total},'last_token_usage':{'total_tokens':last}}}}
        self.ingest('claude',[claude('a',100,at(1)),claude('b',50,at(0)),claude('old',9000,at(20))],'/w/shop')
        self.ingest('claude',[claude('a',100,at(1))],'/w/shop') # the same request in a resumed chat
        sid=self.ingest('codex',[codex(1000,30,at(1,1)),codex(1100,100,at(1))],'/w/web') # earlier history before this week is not counted
        self.ingest('codex',[codex(1500,400,at(0))],'/w/web',sid)
        result=week(self.catalog,NOW);self.assertEqual(len(result['days']),7)
        self.assertEqual([(d['claude'],d['codex']) for d in result['days'][-2:]],[(100,130),(50,400)]);self.assertEqual(sum(d['claude']+d['codex'] for d in result['days']),680)
        self.assertEqual(result['projects'],[{'name':'web','tokens':530},{'name':'shop','tokens':150}]);self.assertEqual(result['models'][0]['name'],'gpt-5.5-codex')
        self.assertAlmostEqual(result['cost']['minimum'],150*4/1e6)
        self.assertEqual(len(self.catalog.telemetry('codex',sid)),1) # the chat's own totals are unchanged
        self.assertEqual([tokens(n) for n in (999,1200,12_400_000,2e9)],['999','1.2K','12.4M','2B'])
    def test_one_summary_each_evening(self):
        events=EventStore(self.root);app=SimpleNamespace(events=events,runtime=SimpleNamespace(catalog=self.catalog),config={'computer':{'name':'Mac'}});pump=EventPump(app)
        evening=datetime.now().astimezone().replace(hour=20,minute=5);find=lambda:[e for e in events.page(0)['events'] if e['kind']=='summary']
        pump.summary(evening);self.assertEqual(find(),[]) # an empty day says nothing
        events=app.events=EventStore(self.root/'two') if (self.root/'two').mkdir() is None else None
        events.append('1','finished',{});events.append('2','failed',{})
        pump.summary(evening.replace(hour=19));self.assertEqual(find(),[])
        pump.summary(evening);pump.summary(evening);self.assertEqual([e['body'] for e in find()],['1 task finished, 1 task stopped with an error.'])


if __name__=='__main__':unittest.main()
