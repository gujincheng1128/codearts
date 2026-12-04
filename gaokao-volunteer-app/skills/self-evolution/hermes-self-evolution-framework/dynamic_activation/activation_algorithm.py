"""
动态层激活算法
根据任务类型、复杂度、优先级动态激活相关层
"""

def dynamic_layer_activation(task_type, complexity_score, priority):
    """
    动态层激活算法
    
    Args:
        task_type: 任务类型（simple/complex/optimization/error_recovery/closed_loop）
        complexity_score: 复杂度评分（0-100）
        priority: 优先级（low/medium/high）
    
    Returns:
        activated_layers: 激活的层列表
        execution_order: 执行顺序
    """
    
    # 基础激活层（所有任务都激活）
    base_layers = ["L1", "L2"]
    
    # 根据任务类型添加层
    if task_type == "simple":
        activated_layers = base_layers
    elif task_type == "complex":
        activated_layers = base_layers + ["L3", "L4", "L5", "L6"]
    elif task_type == "optimization":
        activated_layers = ["L4", "L5", "L6", "L8"]
    elif task_type == "error_recovery":
        activated_layers = ["L3", "L4", "L6"]
    elif task_type == "closed_loop":
        activated_layers = ["L7", "L8", "L9"]
    else:
        # 默认激活所有层
        activated_layers = ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9"]
    
    # 根据复杂度调整
    if complexity_score > 80:
        if "L7" not in activated_layers:
            activated_layers.append("L7")
    
    # 根据优先级调整
    if priority == "high":
        # 高优先级任务增加协调层
        if "L9" not in activated_layers:
            activated_layers.append("L9")
    
    # 确定执行顺序
    execution_order = determine_execution_order(activated_layers)
    
    return activated_layers, execution_order


def determine_execution_order(activated_layers):
    """
    确定层执行顺序
    
    Args:
        activated_layers: 激活的层列表
    
    Returns:
        execution_order: 执行顺序列表
    """
    
    # 层依赖关系
    dependencies = {
        "L1": [],
        "L2": ["L1"],
        "L3": ["L1", "L2"],
        "L4": ["L1", "L2", "L3"],
        "L5": ["L4"],
        "L6": ["L4", "L5"],
        "L7": ["L1", "L2", "L3", "L4", "L5", "L6"],
        "L8": ["L4", "L5", "L6", "L7"],
        "L9": ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8"]
    }
    
    # 拓扑排序
    execution_order = topological_sort(activated_layers, dependencies)
    
    return execution_order


def topological_sort(activated_layers, dependencies):
    """
    拓扑排序算法
    
    Args:
        activated_layers: 激活的层列表
        dependencies: 层依赖关系字典
    
    Returns:
        sorted_layers: 排序后的层列表
    """
    
    # 初始化
    visited = set()
    sorted_layers = []
    
    # 对每个激活的层进行深度优先搜索
    for layer in activated_layers:
        if layer not in visited:
            dfs(layer, visited, sorted_layers, dependencies, activated_layers)
    
    return sorted_layers


def dfs(layer, visited, sorted_layers, dependencies, activated_layers):
    """
    深度优先搜索辅助函数
    
    Args:
        layer: 当前层
        visited: 已访问层集合
        sorted_layers: 排序后的层列表
        dependencies: 层依赖关系字典
        activated_layers: 激活的层列表
    """
    
    visited.add(layer)
    
    # 遍历当前层的依赖
    for dep in dependencies.get(layer, []):
        if dep in activated_layers and dep not in visited:
            dfs(dep, visited, sorted_layers, dependencies, activated_layers)
    
    # 将当前层添加到排序列表
    sorted_layers.append(layer)


def calculate_performance_improvement(before_metrics, after_metrics):
    """
    计算性能提升
    
    Args:
        before_metrics: 优化前性能指标字典
        after_metrics: 优化后性能指标字典
    
    Returns:
        improvement: 性能提升字典
    """
    
    improvement = {}
    
    for metric in before_metrics:
        if metric in after_metrics and before_metrics[metric] != 0:
            if metric.endswith("_time") or metric.endswith("_consumption") or metric.endswith("_usage"):
                # 越低越好
                improvement[metric] = (before_metrics[metric] - after_metrics[metric]) / before_metrics[metric]
            else:
                # 越高越好
                improvement[metric] = (after_metrics[metric] - before_metrics[metric]) / before_metrics[metric]
    
    return improvement


def log_activation(activated_layers, execution_order, task_type, complexity_score, priority):
    """
    记录激活日志
    
    Args:
        activated_layers: 激活的层列表
        execution_order: 执行顺序列表
        task_type: 任务类型
        complexity_score: 复杂度评分
        priority: 优先级
    """
    
    import json
    import time
    
    log_entry = {
        "timestamp": time.time(),
        "task_type": task_type,
        "complexity_score": complexity_score,
        "priority": priority,
        "activated_layers": activated_layers,
        "execution_order": execution_order
    }
    
    # 读取现有日志
    try:
        with open("dynamic_activation/activation_log.json", "r") as f:
            logs = json.load(f)
    except FileNotFoundError:
        logs = []
    
    # 添加新日志
    logs.append(log_entry)
    
    # 写入日志文件
    with open("dynamic_activation/activation_log.json", "w") as f:
        json.dump(logs, f, indent=2)


# 测试代码
if __name__ == "__main__":
    # 测试动态层激活算法
    test_cases = [
        ("simple", 30, "low"),
        ("complex", 75, "medium"),
        ("optimization", 60, "high"),
        ("error_recovery", 50, "high"),
        ("closed_loop", 40, "medium")
    ]
    
    for task_type, complexity_score, priority in test_cases:
        activated_layers, execution_order = dynamic_layer_activation(task_type, complexity_score, priority)
        print(f"Task Type: {task_type}")
        print(f"Complexity Score: {complexity_score}")
        print(f"Priority: {priority}")
        print(f"Activated Layers: {activated_layers}")
        print(f"Execution Order: {execution_order}")
        print("-" * 50)
        
        # 记录激活日志
        log_activation(activated_layers, execution_order, task_type, complexity_score, priority)