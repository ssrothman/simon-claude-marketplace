"""Tests of batch-jobs/scripts/jobstat.py on a synthetic HTCondor user log (python3 -m unittest discover -s tests)."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'batch-jobs', 'scripts'))
import jobstat  # noqa: E402


def terminated(job, when, end_line, usr, sys_, cpus, mem, mem_req, disk=1000, disk_req=3750, disk_alloc=7597,
               total_usr=None):
    return f"""005 ({job}.000) {when} Job terminated.
	{end_line}
		Usr 0 {usr}, Sys 0 {sys_}  -  Run Remote Usage
		Usr 0 00:00:00, Sys 0 00:00:00  -  Run Local Usage
		Usr 0 {total_usr or usr}, Sys 0 {sys_}  -  Total Remote Usage
	Partitionable Resources :    Usage  Request Allocated
	   Cpus                 :        0        {cpus}         {cpus}
	   Disk (KB)            :   {disk}     {disk_req}      {disk_alloc}
	   GPUs                 :                           0
	   Memory (MB)          :      {mem}     {mem_req}      {mem_req}
	   TimeExecute (s)      :      101
...
"""


def event(code, job, when, text, *more):
    return f"{code} ({job}.000) {when} {text}\n" + "".join(f"\t{m}\n" for m in more) + "...\n"


LOG = (
    # 10.0: done in 60 min, 54 min CPU on 1 core
    event("000", "010.000", "2026-12-01 10:00:00", "Job submitted from host")
    + event("001", "010.000", "2026-12-01 10:00:00", "Job executing on host")
    + event("006", "010.000", "2026-12-01 10:30:00", "Image size of job updated: 132", "132  -  MemoryUsage of job (MB)")
    + terminated("010.000", "2026-12-01 11:00:00", "(1) Normal termination (return value 0)", "00:50:00", "00:04:00", 1, 900, 2000)
    # 10.1: failed with return value 3 after 30 min, 6 min CPU on 2 cores; memory over the request
    + event("001", "010.001", "2026-12-01 10:00:00", "Job executing on host")
    + terminated("010.001", "2026-12-01 10:30:00", "(1) Normal termination (return value 3)", "00:05:00", "00:01:00", 2, 2500, 2000)
    # 10.2: evicted, restarted, killed by signal 9
    + event("001", "010.002", "2026-12-01 10:00:00", "Job executing on host")
    + event("004", "010.002", "2026-12-01 10:10:00", "Job was evicted.")
    + event("001", "010.002", "2026-12-01 10:20:00", "Job executing on host")
    + terminated("010.002", "2026-12-01 10:40:00", "(0) Abnormal termination (signal 9)", "00:19:00", "00:00:00", 1, 100, 2000,
                 total_usr="00:29:00")                          # Total includes the evicted run: the Run line counts
    # 10.3: held with a reason; 10.4: held, released, running since 10:00; 10.5: idle; 10.6: aborted
    + event("001", "010.003", "2026-12-01 10:00:00", "Job executing on host")
    + event("012", "010.003", "2026-12-01 10:05:00", "Job was held.", "Error from slot1: memory limit exceeded",
            "Code 34 Subcode 0")
    + event("012", "010.004", "2026-12-01 09:00:00", "Job was held.", "Transfer input failed")
    + event("013", "010.004", "2026-12-01 09:30:00", "Job was released.")
    + event("001", "010.004", "2026-12-01 10:00:00", "Job executing on host")
    + event("006", "010.004", "2026-12-01 11:00:00", "Image size of job updated: 900", "777  -  MemoryUsage of job (MB)")
    + event("000", "010.005", "2026-12-01 10:00:00", "Job submitted from host")
    + event("009", "010.006", "2026-12-01 10:00:00", "Job was aborted.")
    # 10.7: evicted and not restarted yet: idle again
    + event("001", "010.007", "2026-12-01 10:00:00", "Job executing on host")
    + event("004", "010.007", "2026-12-01 10:10:00", "Job was evicted.")
    # 10.8: held twice, the second reason counts; 10.9: held, released, still idle; 10.10: running for 30 min
    + event("012", "010.008", "2026-12-01 10:00:00", "Job was held.", "first reason")
    + event("013", "010.008", "2026-12-01 10:10:00", "Job was released.")
    + event("012", "010.008", "2026-12-01 10:20:00", "Job was held.", "second reason")
    + event("012", "010.009", "2026-12-01 10:00:00", "Job was held.", "a reason")
    + event("013", "010.009", "2026-12-01 10:10:00", "Job was released.")
    + event("001", "010.010", "2026-12-01 12:30:00", "Job executing on host")
)


class Jobstat(unittest.TestCase):
    def run_log(self, text, *args, raw=None):
        with tempfile.NamedTemporaryFile('wb', suffix='.log', delete=False) as f:
            f.write(raw if raw is not None else text.encode())
        self.addCleanup(os.remove, f.name)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = jobstat.main([f.name, '--now', '2026-12-01 13:00:00'] + list(args))
        lines = out.getvalue().splitlines()
        jobs = {dict(kv.split('=', 1) for kv in l.split())['JOB']: dict(kv.split('=', 1) for kv in l.split())
                for l in lines if l.startswith('JOB=')}
        summary = dict(kv.split('=', 1) for kv in lines[-1].split()) if lines else {}
        return code, jobs, summary, err.getvalue()

    def test_states_and_per_job_values(self):
        code, jobs, s, err = self.run_log(LOG, '--jobs', '--expected-min', '25')
        self.assertEqual(code, 0)
        self.assertEqual({k: v['STATE'] for k, v in jobs.items()},
                         {'10.0': 'done', '10.1': 'failed', '10.2': 'failed', '10.3': 'held', '10.4': 'running',
                          '10.5': 'idle', '10.6': 'aborted', '10.7': 'idle', '10.8': 'held', '10.9': 'idle',
                          '10.10': 'running'})
        self.assertEqual((jobs['10.0']['EXIT'], jobs['10.1']['EXIT'], jobs['10.2']['EXIT']), ('0', '3', 'signal9'))
        self.assertEqual((jobs['10.0']['WALL_MIN'], jobs['10.0']['CPU_EFF']), ('60.0', '0.90'))
        self.assertEqual((jobs['10.1']['WALL_MIN'], jobs['10.1']['CPU_EFF']), ('30.0', '0.10'))   # 6 min / (30 min x 2)
        self.assertEqual((jobs['10.2']['WALL_MIN'], jobs['10.2']['STARTS']), ('20.0', '2'))        # since the restart
        self.assertEqual(jobs['10.2']['CPU_EFF'], '0.95')                                          # 19 min / 20 min
        self.assertEqual((jobs['10.3']['WALL_MIN'], jobs['10.5']['WALL_MIN']), ('-', '-'))         # held, idle
        self.assertEqual((jobs['10.4']['MEM_MB'], jobs['10.4']['CPU_EFF']), ('777', '-'))          # running: 006 only
        self.assertEqual(jobs['10.8']['HOLD'], 'second_reason')
        self.assertEqual(jobs['10.4']['WALL_MIN'], '180.0')                                        # running until --now
        self.assertEqual(jobs['10.3']['HOLD'], 'Error_from_slot1:_memory_limit_exceeded')
        self.assertEqual((jobs['10.0']['MEM_MB'], jobs['10.0']['MEM_REQ_MB'], jobs['10.0']['DISK_KB']), ('900', '2000', '1000'))
        self.assertEqual({k: s[k] for k in ('JOBS', 'IDLE', 'RUNNING', 'HELD', 'DONE', 'FAILED', 'ABORTED')},
                         {'JOBS': '11', 'IDLE': '3', 'RUNNING': '2', 'HELD': '2', 'DONE': '1', 'FAILED': '2', 'ABORTED': '1'})
        self.assertEqual((s['WALL_MIN_MEDIAN'], s['WALL_MIN_MAX'], s['CPU_EFF_MEDIAN']), ('30.0', '60.0', '0.90'))
        self.assertEqual((s['MEM_MB_MAX'], s['MEM_REQ_MB_MAX']), ('2500', '2000'))
        # slow: running and past 2 x 25 min (10.4, 180 min); not 10.10 (30 min) nor the finished 10.0 (60 min)
        self.assertEqual(s['FLAGS'], '10.1:cpu_eff,10.1:mem_over,10.4:slow')
        self.assertIn('held 10.3: Error from slot1: memory limit exceeded', err)

    def test_summary_only_without_expected_time_and_over_requested_memory(self):
        one = event("001", "011.000", "2026-12-01 10:00:00", "Job executing") + terminated(
            "011.000", "2026-12-01 11:00:00", "(1) Normal termination (return value 0)", "00:59:00", "00:00:00", 1, 400, 2000)
        code, jobs, s, _ = self.run_log(one)
        self.assertEqual((code, jobs), (0, {}))
        self.assertEqual(s['FLAGS'], 'mem_request_over_4x_peak')                 # 2000 > 4 x 400
        code, _, s, _ = self.run_log(one.replace('     400     2000', '     600     2000'))
        self.assertEqual(s['FLAGS'], '-')                                        # 2000 < 4 x 600

    def test_binary_bytes_and_unreadable_logs(self):
        code, _, s, _ = self.run_log(None, raw=b'\xff\xfe garbage\n' + LOG.encode())
        self.assertEqual((code, s['JOBS']), (0, '11'))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(jobstat.main(['/nonexistent/condor.log']), 1)
        code, _, _, err = self.run_log('job 3 done\nTraceback ...\n')                # a .out or .err file
        self.assertEqual(code, 1)
        self.assertIn('no HTCondor event found', err)

    def test_month_day_dates_across_new_year(self):
        log = (event("001", "012.000", "12/31 23:00:00", "Job executing on host")
               + event("001", "012.001", "12/31 23:30:00", "Job executing on host")
               + terminated("012.001", "01/01 00:30:00", "(1) Normal termination (return value 0)", "00:59:00", "00:00:00",
                            1, 100, 2000))
        out, err = io.StringIO(), io.StringIO()
        path = os.path.join(tempfile.mkdtemp(), 'ny.log')
        self.addCleanup(os.remove, path)
        with open(path, 'w') as f:
            f.write(log)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            jobstat.main([path, '--jobs', '--now', '2027-01-02 09:00:00', '--expected-min', '30'])
        jobs = {l.split()[0][4:]: dict(kv.split('=', 1) for kv in l.split()) for l in out.getvalue().splitlines() if l.startswith('JOB=')}
        self.assertEqual((jobs['12.0']['WALL_MIN'], jobs['12.1']['WALL_MIN'], jobs['12.1']['CPU_EFF']), ('2040.0', '60.0', '0.98'))
        self.assertIn('12.0:slow', out.getvalue())

    def test_month_day_dates_of_older_versions(self):
        old = LOG.replace('2026-12-01 ', '12/01 ')
        code, jobs, s, _ = self.run_log(old, '--jobs')
        self.assertEqual((code, s['JOBS'], jobs['10.0']['WALL_MIN']), (0, '11', '60.0'))


if __name__ == '__main__':
    unittest.main()
