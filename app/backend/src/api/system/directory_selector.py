# backend/app/api/system/directory_selector.py
from flask import Blueprint, request, jsonify
from tkinter import Tk, filedialog
import threading

directory_selector_bp = Blueprint('directory_selector', __name__)

def select_directory_dialog(title: str, default_path: str = '') -> str:
    """
    使用 tkinter 打开目录选择对话框
    必须在主线程中运行
    """
    root = Tk()
    root.withdraw()  # 隐藏主窗口
    root.attributes('-topmost', True)  # 置顶

    selected_path = filedialog.askdirectory(
        title=title,
        initialdir=default_path if default_path else None
    )

    root.destroy()
    return selected_path

@directory_selector_bp.route('/select-directory', methods=['POST', 'OPTIONS'])
def select_directory():
    """选择目录接口"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        data = request.json
        title = data.get('title', '选择目录')
        default_path = data.get('defaultPath', '')

        # 在主线程中打开对话框
        selected_path = select_directory_dialog(title, default_path)

        if selected_path:
            return jsonify({
                "message": "success",
                "data": {
                    "path": selected_path
                }
            }), 200
        else:
            return jsonify({
                "message": "canceled",
                "data": None
            }), 200

    except Exception as e:
        return jsonify({
            "message": "error",
            "error": str(e)
        }), 500
