# -*- coding: utf-8 -*-

from odoo import models, fields, api


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    sales_target_id = fields.Many2one(
        'sales.target',
        string="Sales Target"
    )

    @api.model
    def create(self, vals):
        """Auto-assign sales target when creating sale order"""
        order = super(SaleOrder, self).create(vals)
        order._assign_sales_target()
        return order

    def write(self, vals):
        """Auto-assign sales target when updating sale order"""
        result = super(SaleOrder, self).write(vals)
        if any(field in vals for field in ['user_id', 'date_order', 'company_id']):
            self._assign_sales_target()
        return result

    def _assign_sales_target(self):
        """Assign sales target based on salesperson and order date"""
        for order in self:
            if order.user_id and order.date_order and order.company_id:
                # Find matching sales target
                target = self.env['sales.target'].search([
                    ('salesperson_id', '=', order.user_id.id),
                    ('start_date', '<=', order.date_order.date()),
                    ('end_date', '>=', order.date_order.date()),
                    ('company_id', '=', order.company_id.id),
                    ('state', 'in', ['draft', 'confirmed'])
                ], limit=1)
                
                if target:
                    order.sales_target_id = target.id