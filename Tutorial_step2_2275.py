```python
import numpy as np
from pyscf import gto, scf

def calculate_dipole_moment(basis_set):
    """
    使用指定的基组计算水分子的总电偶极矩大小。
    
    参数:
    basis_set (str): PySCF 支持的基组名称 (例如 'sto-3g', '6-31g', 'cc-pVDZ')
    
    返回:
    float: 总偶极矩的大小 (单位: Debye)
    """
    
    # 1. 定义分子几何结构
    # 坐标单位为埃 (Angstrom)
    # O: (0.000000, 0.000000, 0.117300)
    # H: (0.000000, 0.757200, -0.469200)
    # H: (0.000000, -0.757200, -0.469200)
    mol = gto.Mole()
    mol.atom = '''
        O 0.000000 0.000000  0.117300
        H 0.000000 0.757200 -0.469200
        H 0.000000 -0.757200 -0.469200
    '''
    mol.basis = basis_set
    mol.unit = 'Angstrom' # 显式指定单位为埃
    mol.charge = 0
    mol.spin = 0
    mol.verbose = 0 # 抑制 PySCF 的详细输出
    mol.build()

    # 2. 执行受限 Hartree-Fock (RHF) 计算以获得密度矩阵
    mf = scf.RHF(mol)
    mf.kernel()
    
    # 获取密度矩阵 (Density Matrix, D)
    # make_rdm1() 返回单粒子密度矩阵
    dm = mf.make_rdm1()

    # 3. 计算核对偶极矩的贡献 (Nuclear Contribution)
    # 公式: mu_nuc = sum(Z_A * R_A)
    # PySCF 内部计算使用原子单位 (Bohr)，charges 属性存储核电荷
    charges = mol.atom_charges()
    coords = mol.atom_coords() # 返回单位为 Bohr 的坐标
    nucl_dip = np.einsum('i,ix->x', charges, coords)

    # 4. 计算电子对偶极矩的贡献 (Electronic Contribution)
    # 公式: mu_elec = -Tr(D * h_1)
    # h_1 是单电子偶极积分矩阵: <phi_mu | r | phi_nu>
    # int1e_r 返回形状为 (3, nao, nao) 的数组，分别对应 x, y, z 分量
    dip_ints = mol.intor('int1e_r', comp=3)
    
    # 计算迹 (Trace): sum(D_uv * h_uv)
    # einsum 'xij,ji->x' 等价于对每个分量矩阵做 trace(D * h)
    elec_dip = -np.einsum('xij,ji->x', dip_ints, dm)

    # 5. 计算总偶极矩向量
    total_dip_au = nucl_dip + elec_dip
    
    # 6. 计算偶极矩大小并转换为 Debye
    # 转换因子: 1 a.u. = 2.541746 Debye
    au2debye = 2.541746
    magnitude_au = np.linalg.norm(total_dip_au)
    magnitude_debye = magnitude_au * au2debye
    
    return magnitude_debye

def solve():
    """
    主函数：针对测试集中的每个基组运行计算并打印结果。
    """
    # 测试集定义的基组列表
    basis_sets = ['sto-3g', '6-31g', 'cc-pVDZ']
    results = []

    for basis in basis_sets:
        # 计算该基组下的偶极矩
        dipole_magnitude = calculate_dipole_moment(basis)
        
        # 结果保留四位小数
        results.append(round(dipole_magnitude, 4))

    # 严格按照题目要求的格式输出最后一行
    # 格式示例: [result1,result2,result3]
    # 注意：逗号后无空格
    print(f"[{','.join(map(str, results))}]")

if __name__ == "__main__":
    solve()
```
