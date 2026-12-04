@echo off
echo EOL专业分数线爬取 - 明天8点启动
D:\ruanjian\python\python3.13\python.exe -c "import time; import datetime; now=datetime.datetime.now(); target=now.replace(hour=8,minute=0,second=0,microsecond=0); diff=(target-now).total_seconds(); diff=diff+86400 if diff<=0 else diff; print(f'等待{int(diff//3600)}小时{int((diff%%3600)//60)}分后启动...'); time.sleep(diff)"
D:\ruanjian\python\python3.13\python.exe D:\CodeArts\gz\gaokao-volunteer-app\crawl_eol_special.py