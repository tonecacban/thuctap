# -*- coding: utf-8 -*-
{
    'name': 'Sales Target',
    'version': '18.0.1.0',
    'category': 'Sales',
    'summary': 'Module quản lý mục tiêu bán hàng',
    'description': """
        Module Sales Target
        ===================
        
        Module này cho phép quản lý mục tiêu bán hàng cho nhân viên và phòng ban.
    """,
    'author': 'Your Company',
    'website': 'https://www.yourcompany.com',
    'depends': ['base', 'sale', 'sales_team', 'account', 'mail'],
    'models': [
        'models/sales_target.py',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rules.xml',
        'data/email_templates.xml',
        'views/sales_target_views.xml',
        'views/sales_target_menus.xml',
    ],
    'demo': [
        'demo/sales_target_demo.xml',
    ],

    'installable': True,
    'auto_install': False,
    'application': True,
    'license': 'LGPL-3',
}
