#!/bin/bash
python approute.py &
python interface.py &
python system_info.py &
python bfd_sessions.py &
python aci_health_collector.py &
python omp_summary.py
wait
