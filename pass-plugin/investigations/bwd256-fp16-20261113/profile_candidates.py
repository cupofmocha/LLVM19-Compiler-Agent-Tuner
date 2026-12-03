"""Collect the same Nsight counters for the custom passes, leaving baseline profiles intact."""
from pathlib import Path
import run as r

def main():
    paths=[('stores-v2',r.HERE/'build/merge-tail-stores-v2/k.cubin'),
           ('stores-converts-dot',r.HERE/'build/stores-sink-converts-dot/k.cubin')]
    r.profile([(label,path) for label,path in paths if path.exists()])
    r.log('Custom pass profiles completed')

if __name__=='__main__':main()
