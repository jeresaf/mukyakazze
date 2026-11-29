"""Queue lifecycle tests without Docker or database access."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from hashlib import sha256
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('render_jobs', Path(__file__).with_name('render-jobs.py'))
q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
IMAGE = 'sha256:'+'a'*64
DATA = b'synthetic frozen archive'
HASH = sha256(DATA).hexdigest()


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)/'queue'
        self.source = Path(self.tmp.name)/'source.zip'; self.source.write_bytes(DATA)

    def submit(self):
        return q.submit(self.root,self.source,HASH)

    def good_renderer(self,job,state,image):
        self.assertEqual(image,IMAGE)
        dest=job/'output'/'artifacts'; dest.mkdir()
        names=['magazine.html','magazine.pdf','caption.txt','geometry.json']+[f'page-{i:02}.png' for i in range(1,6)]
        files=[]
        for name in names:
            data=name.encode(); (dest/name).write_bytes(data)
            files.append(dict(path=name,size_bytes=len(data),sha256=sha256(data).hexdigest()))
        (dest/'manifest.json').write_text(json.dumps(dict(schema='mukyakazze.magazine.export/1',purpose='INTERNAL_EDITORIAL_PREVIEW',bundle_sha256=HASH,snapshot_sha256='b'*64,page_count=5,files=files)))

    def test_success_and_no_rerun(self):
        first=self.submit(); second=self.submit()
        self.assertNotEqual(first['id'],second['id'])
        result=q.run_next(self.root,IMAGE,self.good_renderer)
        self.assertEqual(result['id'],first['id']); self.assertEqual(result['state'],'SUCCEEDED')
        self.assertEqual(result['page_count'],5)
        self.assertEqual(q.run_next(self.root,IMAGE,self.good_renderer)['id'],second['id'])
        self.assertIsNone(q.run_next(self.root,IMAGE,self.good_renderer))

    def test_wrong_digest(self):
        with self.assertRaises(ValueError): q.submit(self.root,self.source,'0'*64)
        self.assertEqual(q.jobs(self.root),[])

    def test_size_limit(self):
        with patch.object(q,'MAX_BUNDLE',1), self.assertRaises(ValueError): self.submit()
        self.assertEqual(q.jobs(self.root),[])

    def test_queue_limit(self):
        self.submit()
        with patch.object(q,'MAX_JOBS',1), self.assertRaises(ValueError): self.submit()

    def test_modified_input(self):
        job=self.root/self.submit()['id']; p=job/'input.zip'; p.chmod(0o600); p.write_bytes(b'changed')
        result=q.run_next(self.root,IMAGE,lambda *_: self.fail('Renderer should not run'))
        self.assertEqual(result['state'],'FAILED')

    def test_failed_renderer(self):
        self.submit()
        def fail(*_): raise RuntimeError('synthetic failure')
        self.assertEqual(q.run_next(self.root,IMAGE,fail)['state'],'FAILED')
        self.assertIsNone(q.run_next(self.root,IMAGE,fail))

    def test_corrupt_output(self):
        self.submit()
        def corrupt(job,state,image):
            self.good_renderer(job,state,image); (job/'output/artifacts/page-01.png').write_bytes(b'wrong')
        self.assertEqual(q.run_next(self.root,IMAGE,corrupt)['state'],'FAILED')

    def test_interrupted_container_blocks_queue(self):
        self.submit(); self.submit()
        def interrupt(job,state,image):
            state['container_id']='f'*64; raise RuntimeError('uncertain cleanup')
        self.assertEqual(q.run_next(self.root,IMAGE,interrupt)['state'],'RUNNING')
        with self.assertRaises(ValueError): q.run_next(self.root,IMAGE,self.good_renderer)

    def test_symlink_output_rejected(self):
        self.submit()
        def unsafe(job,state,image):
            self.good_renderer(job,state,image); path=job/'output/artifacts/page-01.png'; path.unlink(); path.symlink_to(self.source)
        self.assertEqual(q.run_next(self.root,IMAGE,unsafe)['state'],'FAILED')

    def test_mutable_image_tag_rejected(self):
        self.submit()
        with self.assertRaises(ValueError): q.run_next(self.root,'renderer:latest',self.good_renderer)

    def test_private_queue_required(self):
        self.root.mkdir(mode=0o755); self.root.chmod(0o755)
        with self.assertRaises(ValueError): self.submit()


if __name__=='__main__': unittest.main()
