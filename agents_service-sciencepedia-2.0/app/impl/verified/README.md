# Problems Verified

## How to Collect Verified Problems 
Change to the verfied problems directory, and then just run the python script
`verify_collect.py`, 

```bash
python verify_collect.py raw_directory [batch_time]
```
The positional `raw_directory` is the path to the raw directory. The optional
`batch_time` is a string of `isoformat()` of `datetime`. It is the time after which
the problems are collected, with a default `"1900-06-15T00:00:00"` in which case all
problems are collected. 

For the first time run, one can just omit the `batch_time` to collect all problmes.
For each subsequent run, the most recent `batch_time` is updated and stored in the
`last_batch_time.txt`. Therefore, each time one should supply the `batch_time` in
this file to automate the process of uniuqe new problem collection.
