# -*- coding: utf-8 -*-
"""
测试 pandas 打包
"""

import pandas as pd

if __name__ == '__main__':
    df = pd.DataFrame({'a': [1, 2, 3], 'b': ['x', 'y', 'z']})
    print(df)
    print("Pandas test successful!")