import mysql.connector
from mysql.connector import Error
import os
import json
from datetime import datetime
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()
def connect_to_database(host, user, password, database=None, port=3306):
    """
    连接到MySQL数据库
    
    参数:
        host: 数据库主机地址
        user: 数据库用户名
        password: 数据库密码
        database: 数据库名称（可选）
        port: 端口号（默认3306）
    
    返回:
        connection: 数据库连接对象，如果连接失败则返回None
    """
    connection = None
    try:
        connection = mysql.connector.connect(
            host=host,
            user=user,
            password=password,
            database=database,
            port=port
        )
        
        if connection.is_connected():
            db_info = connection.get_server_info()
            print(f"成功连接到MySQL服务器，版本: {db_info}")
            if database:
                print(f"当前数据库: {database}")
            return connection
            
    except Error as e:
        print(f"连接MySQL数据库时出错: {e}")
        return None
    
    return connection

def execute_query(connection, query, params=None):
    """
    执行SQL查询
    
    参数:
        connection: 数据库连接对象
        query: SQL查询语句
        params: 查询参数（可选，用于防止SQL注入）
    
    返回:
        results: 查询结果列表
    """
    cursor = connection.cursor()
    try:
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        
        results = cursor.fetchall()
        return results
    except Error as e:
        print(f"执行查询时出错: {e}")
        return None
    finally:
        cursor.close()

def execute_update(connection, query, params=None):
    """
    执行SQL更新操作（INSERT, UPDATE, DELETE）
    
    参数:
        connection: 数据库连接对象
        query: SQL更新语句
        params: 查询参数（可选，用于防止SQL注入）
    
    返回:
        affected_rows: 受影响的行数
    """
    cursor = connection.cursor()
    try:
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        
        connection.commit()
        affected_rows = cursor.rowcount
        return affected_rows
    except Error as e:
        print(f"执行更新时出错: {e}")
        connection.rollback()
        return 0
    finally:
        cursor.close()

def query_problems_by_ids(connection, ids):
    """
    查询problems表中指定ID的数据
    
    参数:
        connection: 数据库连接对象
        ids: ID列表，例如 [2275, 2276, 2277, 2278]
    
    返回:
        results: 查询结果列表，每个元素是一个字典
    """
    cursor = connection.cursor(dictionary=True)  # 使用字典游标，返回字典格式
    try:
        # 构建查询语句，使用IN子句查询多个ID
        placeholders = ','.join(['%s'] * len(ids))
        query = f"SELECT * FROM problems WHERE id IN ({placeholders})"
        
        cursor.execute(query, ids)
        results = cursor.fetchall()
        
        # 将datetime等类型转换为字符串，以便JSON序列化
        for result in results:
            for key, value in result.items():
                if isinstance(value, (datetime,)):
                    result[key] = value.isoformat()
                elif isinstance(value, (bytes,)):
                    result[key] = value.decode('utf-8')
        
        return results
    except Error as e:
        print(f"查询problems表时出错: {e}")
        return None
    finally:
        cursor.close()

def export_to_json(data, filename):
    """
    将数据导出为JSON文件
    
    参数:
        data: 要导出的数据（列表或字典）
        filename: 输出文件名
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"数据已成功导出到: {filename}")
        print(f"共导出 {len(data)} 条记录")
    except Exception as e:
        print(f"导出JSON文件时出错: {e}")

def close_connection(connection):
    """
    关闭数据库连接
    
    参数:
        connection: 数据库连接对象
    """
    if connection and connection.is_connected():
        connection.close()
        print("MySQL连接已关闭")

# 使用示例
if __name__ == "__main__":
    # 请替换为您的实际数据库信息
    HOST = os.getenv("MYSQL_DB_HOST")  # 替换为您的数据库主机地址
    USER = os.getenv("MYSQL_DB_USER")   # 替换为您的用户名
    PASSWORD = os.getenv("MYSQL_DB_PASSWORD")   # 替换为您的密码
    DATABASE = "test_tools"  # 可选：指定要连接的数据库名称
    PORT = 3306  # 可选：如果不是默认端口3306，请修改
    
    # 连接到数据库
    conn = connect_to_database(HOST, USER, PASSWORD, DATABASE, PORT)
    
    if conn:
        # 查询problems表中id为2275-2278的数据
        problem_ids = [2275, 2276, 2277, 2278]
        print(f"\n正在查询problems表中ID为 {problem_ids} 的数据...")
        
        results = query_problems_by_ids(conn, problem_ids)
        
        if results:
            # 导出为JSON文件
            output_filename = "problems_2275-2278.json"
            export_to_json(results, output_filename)
        else:
            print("未找到匹配的数据")
        
        # 关闭连接
        close_connection(conn)
