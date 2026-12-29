"""组件扫描加语义推断 独立可运行

扫描 FairyGUI 工程的 assets 目录各 package.xml 获取组件清单
用正则词表推断每个组件的语义类型
输出 JSON 到 stdout 供 orch-plan.py 或其他工具调用

用法 python component-scanner.py <project_dir>

扫描流程
  扫描 assets 各包 package xml
      |
      v
  解析 component 节点提取 name 属性 去掉 xml 后缀
      |
      v
  关键词正则词表推断语义类型
      |
      v
  输出 JSON 到 stdout 含 components count warnings
"""
import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET


# 语义类型推断词表 移植自 registry-infer.ts SEMANTIC_TYPE_RULES
# 组件名匹配正则即返回对应语义类型 不匹配则用组件名本身
SEMANTIC_TYPE_RULES = [
    (re.compile(r'confirm', re.I), 'ConfirmDialog'),
    (re.compile(r'^(notice|message|msg|tip)', re.I), 'MessageDialog'),
    (re.compile(r'dialog|popup|modal', re.I), 'MessageDialog'),
    (re.compile(r'^button.*(primary|main|confirm)|^(btn_?ok|ok_?button)', re.I), 'PrimaryButton'),
    (re.compile(r'^button.*(secondary|cancel|gray)|^close', re.I), 'SecondaryButton'),
    (re.compile(r'^button|^btn', re.I), 'PrimaryButton'),
    (re.compile(r'card|item|slot(?!s)', re.I), 'ItemCard'),
    (re.compile(r'^panel|frame|container|window', re.I), 'Panel'),
    (re.compile(r'bar$|progress', re.I), 'ProgressBar'),
    (re.compile(r'label$|title$|text$', re.I), 'TextPrimitive'),
]


def scan_components(project_dir):
    """扫描 project_dir/assets/ 各包目录的 package.xml 返回组件清单

    返回 (components, warnings)
    components 每项含 id name package
    """
    assets_dir = os.path.join(project_dir, 'assets')
    warnings = []

    if not os.path.isdir(assets_dir):
        return [], [f'assets 目录不存在 {assets_dir}']

    components = []
    for pkg_dir_name in sorted(os.listdir(assets_dir)):
        pkg_dir = os.path.join(assets_dir, pkg_dir_name)
        if not os.path.isdir(pkg_dir):
            continue

        pkg_xml_path = os.path.join(pkg_dir, 'package.xml')
        if not os.path.isfile(pkg_xml_path):
            warnings.append(f'跳过包 {pkg_dir_name} 无 package.xml')
            continue

        try:
            tree = ET.parse(pkg_xml_path)
            root = tree.getroot()
        except ET.ParseError as e:
            warnings.append(f'包 {pkg_dir_name} package.xml 解析失败 {e}')
            continue

        # 优先从 publish 标签取包名 没有则用目录名
        pkg_name = pkg_dir_name
        publish = root.find('publish')
        if publish is not None and publish.get('name'):
            pkg_name = publish.get('name')

        # 遍历 resources/component 节点
        resources = root.find('resources')
        if resources is None:
            warnings.append(f'包 {pkg_dir_name} 无 resources 节点')
            continue

        for comp in resources.findall('component'):
            name_attr = comp.get('name', '')
            # name 属性形如 ButtonPrimary.xml 去掉后缀得到组件名
            if name_attr.endswith('.xml'):
                comp_name = name_attr[:-4]
            else:
                comp_name = name_attr
            if not comp_name:
                continue
            # path 属性 形如 /components/ 或 / 缺省 / 规范化去掉首尾斜杠
            comp_path = comp.get('path', '/')
            exported_attr = comp.get('exported', 'false')
            components.append({
                'id': f'{pkg_name}/{comp_name}',
                'name': comp_name,
                'package': pkg_name,
                # 5 位 base36 资源 id 用于 orch-build 拼接 component src 属性
                'resourceId': comp.get('id', ''),
                # 资源路径 /components/ 或 / 用于 orch-build 决定文件落点
                'path': comp_path,
                # 是否导出 exported=true 的组件可被其他包引用
                'exported': exported_attr.lower() == 'true',
            })

    return components, warnings


def infer_semantic_type(component_name):
    """组件名正则匹配标准词表 返回语义类型

    不匹配则返回组件名本身作为语义类型
    """
    for pattern, semantic_type in SEMANTIC_TYPE_RULES:
        if pattern.search(component_name):
            return semantic_type
    return component_name


def run_scan(project_dir):
    """执行扫描加推断 返回完整结果 dict

    供 import 调用 也供 main 组装 JSON 输出
    """
    components, warnings = scan_components(project_dir)

    # 推断语义类型
    for comp in components:
        comp['semanticType'] = infer_semantic_type(comp['name'])

    return {
        'components': components,
        'count': len(components),
        'warnings': warnings,
    }


def main():
    """CLI 入口 解析参数 输出 JSON 到 stdout"""
    # 管道环境下强制 UTF-8 防 cp936 乱码
    _ensure_utf8()

    parser = argparse.ArgumentParser(
        description='组件扫描加语义推断 扫描 FairyGUI 工程组件清单并推断语义类型'
    )
    parser.add_argument('project_dir', help='FairyGUI 工程目录')
    args = parser.parse_args()

    project_dir = os.path.abspath(args.project_dir)

    result = run_scan(project_dir)

    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()  # 末尾换行


def _ensure_utf8():
    """强制 stdout stderr 用 UTF-8 编码"""
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except (AttributeError, Exception):
        pass


if __name__ == '__main__':
    main()
