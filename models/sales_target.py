# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class SalesTarget(models.Model):
    _name = 'sales.target'
    _description = 'Sales Target'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Target Name', required=True, tracking=True)
    
    # Salesperson and team
    salesperson_id = fields.Many2one('res.users', string='Salesperson', required=True, 
                                   default=lambda self: self.env.user, tracking=True)
    team_id = fields.Many2one('crm.team', string='Sales Team', tracking=True)
    
    # Date range
    start_date = fields.Date(
    string='Start Date',
    required=True,
    tracking=True,
    default=fields.Date.context_today
)

    end_date = fields.Date(string="End Date", required=True)
    # Responsible and company
    responsible_id = fields.Many2one('res.users', string='Responsible', 
                                   default=lambda self: self.env.user, tracking=True)
    company_id = fields.Many2one('res.company', string='Company', 
                               default=lambda self: self.env.company, tracking=True)
    currency_id = fields.Many2one('res.currency', string='Currency', 
                                default=lambda self: self.env.company.currency_id, tracking=True)
    
    # Target type selection
    target_type = fields.Selection([
        ('sale_order_confirm', 'Sale Order Confirm'),
        ('invoice_validate', 'Invoice Validate'),
        ('invoice_paid', 'Invoice Paid')
    ], string='Target Type', required=True, default='sale_order_confirm', tracking=True)
    
    # Target amounts
    target_amount = fields.Monetary(string='Target Amount', currency_field='currency_id', 
                                  default=0.0, tracking=True)
    
    # Status
    state = fields.Selection([
        ('draft', 'Draft'),
        ('open', 'Open'),
        ('closed', 'Closed')
    ], string='Status', default='draft', tracking=True)
    
    # Computed fields for actual achievements
    @api.depends('salesperson_id', 'start_date', 'end_date', 'target_type', 'company_id')
    def _compute_actual_achievements(self):
        for record in self:
            if not all([record.salesperson_id, record.start_date, record.end_date]):
                record.actual_achievement = 0.0
                record.invoice_total = 0.0
                record.invoice_paid_total = 0.0
                return
                
            domain = [
                ('user_id', '=', record.salesperson_id.id),
                ('date_order', '>=', record.start_date),
                ('date_order', '<=', record.end_date),
                ('company_id', '=', record.company_id.id)
            ]
            
            if record.target_type == 'sale_order_confirm':
                # Total confirmed sales
                sale_orders = self.env['sale.order'].search(domain + [('state', 'in', ['sale', 'done'])])
                record.actual_achievement = sum(sale_orders.mapped('amount_total'))
            elif record.target_type == 'invoice_validate':
                # Total invoiced amount - link through sale order
                sale_orders = self.env['sale.order'].search(domain + [('state', 'in', ['sale', 'done'])])
                invoice_ids = []
                for order in sale_orders:
                    invoice_ids.extend(order.invoice_ids.filtered(lambda inv: inv.state == 'posted').ids)

                invoices = self.env['account.move'].browse(invoice_ids)
                record.actual_achievement = sum(invoices.mapped('amount_total'))
            elif record.target_type == 'invoice_paid':
                # Total paid amount - link through sale order
                sale_orders = self.env['sale.order'].search(domain + [('state', 'in', ['sale', 'done'])])
                invoice_ids = []
                for order in sale_orders:
                    invoice_ids.extend(order.invoice_ids.filtered(lambda inv: inv.payment_state == 'paid').ids)

                invoices = self.env['account.move'].browse(invoice_ids)
                record.actual_achievement = sum(invoices.mapped('amount_total'))
            
            # Calculate invoice totals for all types - link through sale orders
            all_sale_orders = self.env['sale.order'].search(domain + [('state', 'in', ['sale', 'done'])])
            all_invoice_ids = []
            for order in all_sale_orders:
                all_invoice_ids.extend(order.invoice_ids.filtered(lambda inv: inv.state == 'posted').ids)

            all_invoices = self.env['account.move'].browse(all_invoice_ids)
            record.invoice_total = sum(all_invoices.mapped('amount_total'))

            paid_invoices = all_invoices.filtered(lambda inv: inv.payment_state == 'paid')
            record.invoice_paid_total = sum(paid_invoices.mapped('amount_total'))
    
    actual_achievement = fields.Monetary(string='Actual Achievement', currency_field='currency_id',
                                       compute='_compute_actual_achievements', store=True)
    invoice_total = fields.Monetary(string='Total Invoiced', currency_field='currency_id',
                                  compute='_compute_actual_achievements', store=True)
    invoice_paid_total = fields.Monetary(string='Total Paid', currency_field='currency_id',
                                       compute='_compute_actual_achievements', store=True)
    
    # Achievement percentages
    @api.depends('target_amount', 'actual_achievement')
    def _compute_achievement_percentage(self):
        for record in self:
            if record.target_amount > 0:
                record.achievement_percentage = (record.actual_achievement / record.target_amount) * 100
            else:
                record.achievement_percentage = 0.0
    
    @api.depends('target_amount', 'invoice_total')
    def _compute_invoice_achievement_percentage(self):
        for record in self:
            if record.target_amount > 0:
                record.invoice_achievement_percentage = (record.invoice_total / record.target_amount) * 100
            else:
                record.invoice_achievement_percentage = 0.0
    
    @api.depends('target_amount', 'invoice_paid_total')
    def _compute_paid_achievement_percentage(self):
        for record in self:
            if record.target_amount > 0:
                record.paid_achievement_percentage = (record.invoice_paid_total / record.target_amount) * 100
            else:
                record.paid_achievement_percentage = 0.0
    
    achievement_percentage = fields.Float(string='Achievement %', compute='_compute_achievement_percentage', store=True)
    invoice_achievement_percentage = fields.Float(string='Invoice Achievement %', compute='_compute_invoice_achievement_percentage', store=True)
    paid_achievement_percentage = fields.Float(string='Paid Achievement %', compute='_compute_paid_achievement_percentage', store=True)
    
    # Theoretical Achievement calculation based on current date
    @api.depends('target_amount', 'start_date', 'end_date', 'actual_achievement')
    def _compute_theoretical_achievement(self):
        for record in self:
            if not all([record.target_amount, record.start_date, record.end_date]):
                record.theoretical_achievement = 0.0
                record.theoretical_achievement_percentage = 0.0
                record.theoretical_achievement_status = 'completed'
                return
            
            today = fields.Date.today()
            
            # Check if current month matches with start or end date
            current_month = today.month
            current_year = today.year
            start_month = record.start_date.month
            start_year = record.start_date.year
            end_month = record.end_date.month
            end_year = record.end_date.year
            
            # If current month is not within the target period, status is Completed
            if (current_year < start_year or 
                (current_year == start_year and current_month < start_month) or
                current_year > end_year or 
                (current_year == end_year and current_month > end_month)):
                record.theoretical_achievement = record.target_amount
                record.theoretical_achievement_percentage = 100.0
                record.theoretical_achievement_status = 'completed'
                return
            
            # Calculate theoretical achievement based on current day
            # Total days = days between start and end date
            total_days = (record.end_date - record.start_date).days + 1
            current_day = today.day
            
            # Theoretical achievement = (Target amount / Total days) * current day
            # Example: (10000 / 30) * 17 = 5666.67
            record.theoretical_achievement = (record.target_amount / total_days) * current_day
            
            # Theoretical achievement percentage = (Theoretical Achievement * 100) / Target Amount
            if record.target_amount > 0:
                record.theoretical_achievement_percentage = (record.theoretical_achievement * 100) / record.target_amount
            else:
                record.theoretical_achievement_percentage = 0.0
            
            # Determine status based on actual vs theoretical achievement
            if record.actual_achievement > record.theoretical_achievement:
                record.theoretical_achievement_status = 'above_target'  # Above Target
            elif record.actual_achievement < record.theoretical_achievement:
                record.theoretical_achievement_status = 'below_target'  # Below Target
            else:
                record.theoretical_achievement_status = 'on_target'  # On Target
    
    theoretical_achievement = fields.Monetary(string='Theoretical Achievement', 
                                            currency_field='currency_id',
                                            compute='_compute_theoretical_achievement', store=True)
    theoretical_achievement_percentage = fields.Float(string='Theoretical Achievement %', 
                                                     compute='_compute_theoretical_achievement', store=True)
    theoretical_achievement_status = fields.Selection([
    ('above_target', 'Above Target'),
    ('on_target', 'On Target'),
    ('below_target', 'Below Target'),
    ('completed', 'Completed'),
    ('no_data', 'No Data')
], string='Theoretical Status', compute='_compute_theoretical_achievement', store=True)

    
    # Theoretical vs Actual Percentage
    theoretical_vs_actual_percentage = fields.Float(string='Theoretical vs Actual %', 
                                                   compute='_compute_theoretical_vs_actual_percentage', store=True)
    
    @api.depends('target_amount', 'start_date', 'end_date', 'actual_achievement')
    def _compute_theoretical_vs_actual_percentage(self):
        for record in self:
            if not all([record.target_amount, record.start_date, record.end_date]):
                record.theoretical_vs_actual_percentage = 0.0
                return
            
            today = fields.Date.today()
            
            # Check if current month matches with start or end date
            current_month = today.month
            current_year = today.year
            start_month = record.start_date.month
            start_year = record.start_date.year
            end_month = record.end_date.month
            end_year = record.end_date.year
            
            # If current month is not within the target period, status is Completed
            if (current_year < start_year or 
                (current_year == start_year and current_month < start_month) or
                current_year > end_year or 
                (current_year == end_year and current_month > end_month)):
                # If completed, compare actual vs target
                if record.target_amount > 0:
                    record.theoretical_vs_actual_percentage = (record.actual_achievement * 100) / record.target_amount
                else:
                    record.theoretical_vs_actual_percentage = 0.0
                return
            
            # Calculate theoretical achievement based on current day
            # Total days = days between start and end date
            total_days = (record.end_date - record.start_date).days + 1
            current_day = today.day
            
            # Theoretical achievement = (Target amount / Total days) * current day
            theoretical_achievement = (record.target_amount / total_days) * current_day
            
            # Theoretical vs Actual % = (Actual Achievement * 100) / Theoretical Achievement
            if theoretical_achievement > 0:
                record.theoretical_vs_actual_percentage = (record.actual_achievement * 100) / theoretical_achievement
            else:
                record.theoretical_vs_actual_percentage = 0.0
    
    # Theoretical vs Actual comparison
    @api.depends('target_amount', 'actual_achievement')
    def _compute_theoretical_vs_actual(self):
        for record in self:
            record.theoretical_vs_actual_amount = record.actual_achievement - record.target_amount
            if record.target_amount > 0:
                record.theoretical_vs_actual_percentage = ((record.actual_achievement - record.target_amount) / record.target_amount) * 100
            else:
                record.theoretical_vs_actual_percentage = 0.0
    
    theoretical_vs_actual_amount = fields.Monetary(string='Difference', 
                                                 currency_field='currency_id',
                                                 compute='_compute_theoretical_vs_actual', store=True)
    theoretical_vs_actual_percentage = fields.Float(string='Difference %', 
                                                   compute='_compute_theoretical_vs_actual', store=True)
    
    # Computed field for sale order count
    sale_order_count = fields.Integer(string='Sale Order Count', default=0)
    order_ids = fields.One2many(
    'sale.order', 
    compute='_compute_order_ids',
    string='Sales Orders'
)

    
    sale_order_ids = fields.Many2many('sale.order', string='Sales Orders', compute='_compute_sale_order_ids', store=False)
    
    @api.depends('salesperson_id', 'start_date', 'end_date')
    def _compute_order_ids(self):
        for record in self:
            if record.salesperson_id and record.start_date and record.end_date:
                orders = self.env['sale.order'].search([
                    ('user_id', '=', record.salesperson_id.id),
                    ('date_order', '>=', record.start_date),
                    ('date_order', '<=', record.end_date),
                    ('state', 'in', ['sale', 'done'])
                ])
                record.order_ids = orders
                record.sale_order_count = len(orders)
                record.sale_total = sum(orders.mapped('amount_total'))
            else:
                record.order_ids = False
                record.sale_order_count = 0
                record.sale_total = 0

    @api.depends('salesperson_id', 'start_date', 'end_date')
    def _compute_sale_order_count(self):
        for record in self:
            try:
                if record.salesperson_id and record.start_date and record.end_date:
                    sale_orders = self.env['sale.order'].search([
                        ('user_id', '=', record.salesperson_id.id),
                        ('date_order', '>=', record.start_date),
                        ('date_order', '<=', record.end_date),
                        ('state', 'in', ['sale', 'done'])
                    ])
                    record.sale_order_count = len(sale_orders)
                else:
                    record.sale_order_count = 0
            except Exception:
                record.sale_order_count = 0
    
    active = fields.Boolean(string='Active', default=True)
    
    # Theoretical achievement computation
    @api.depends('target_amount', 'start_date', 'end_date', 'actual_achievement')
    def _compute_theoretical_achievement(self):
        from datetime import date
        today = date.today()

        for record in self:
            if record.start_date and record.end_date and record.target_amount:
                start_date = record.start_date
                end_date = record.end_date

                if today < start_date:
                    record.theoretical_achievement = 0.0
                    record.theoretical_achievement_percentage = 0.0
                    record.theoretical_achievement_status = 'no_data'

                elif today > end_date:
                    record.theoretical_achievement = record.target_amount
                    record.theoretical_achievement_percentage = 100.0
                    record.theoretical_achievement_status = 'completed'

                else:
                    # Tính số ngày
                    total_days = (end_date - start_date).days
                    elapsed_days = (today - start_date).days
                    time_percentage = (elapsed_days / total_days) * 100 if total_days > 0 else 0

                    record.theoretical_achievement = record.target_amount * (time_percentage / 100)
                    record.theoretical_achievement_percentage = time_percentage

                # So sánh actual vs theoretical để set status
                    if record.actual_achievement > record.theoretical_achievement:
                        record.theoretical_achievement_status = 'above_target'
                    elif record.actual_achievement < record.theoretical_achievement:
                        record.theoretical_achievement_status = 'below_target'
                    else:
                        record.theoretical_achievement_status = 'on_target'

            else:
                record.theoretical_achievement = 0.0
                record.theoretical_achievement_percentage = 0.0
                record.theoretical_achievement_status = 'no_data'

    
    # Actions
    def action_confirm(self):
        for record in self:
            if record.state == 'draft':
                record.state = 'open'
                record._send_notification_email('open')
    
    def action_close(self):
        for record in self:
            if record.state == 'open':
                record.state = 'closed'
                record._send_notification_email('closed')
    
    def action_draft(self):
        for record in self:
            record.state = 'draft'
    
    def action_send_mail(self):
        """Open mail composer to send email about this sales target"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Send Mail',
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_model': 'sales.target',
                'default_res_ids': [self.id],
                'default_composition_mode': 'comment',
                'default_subject': f'Sales Target Update: {self.name}',
                'default_body': f'Hi,\n\nI would like to discuss about the Sales Target: {self.name}\n\nCurrent Status: {self.state}\nTarget Amount: {self.target_amount}\nActual Achievement: {self.actual_achievement}\n\nPlease let me know your thoughts.\n\nBest regards,\n{self.env.user.name}',
            }
        }
    
    def _send_notification_email(self, state):
        """Send email notification based on state"""
        # Force compute all computed fields before sending email
        self._compute_actual_achievements()
        self._compute_theoretical_achievement()

        # Also ensure all computed fields are properly calculated
        # by triggering a read operation which forces computation
        _ = self.actual_achievement
        _ = self.achievement_percentage
        _ = self.theoretical_vs_actual_amount
        _ = self.theoretical_vs_actual_percentage
        _ = self.theoretical_achievement
        _ = self.theoretical_achievement_percentage
        _ = self.theoretical_achievement_status

        template = False
        if state == 'open':
            template = self.env.ref('sales_target.email_template_target_confirmed', False)
        elif state == 'closed':
            template = self.env.ref('sales_target.email_template_target_closed', False)

        if template:
            # Ensure all computed fields are calculated before sending
            self._compute_actual_achievements()
            self._compute_theoretical_achievement()

            # Trigger computation by accessing the fields
            _ = self.actual_achievement
            _ = self.achievement_percentage
            _ = self.theoretical_vs_actual_amount
            _ = self.theoretical_vs_actual_percentage
            _ = self.theoretical_achievement
            _ = self.theoretical_achievement_percentage
            _ = self.theoretical_achievement_status

            # Send email
            template.send_mail(self.id, force_send=True)

    def _get_email_template_data(self):
        """Get email template data with computed values"""
        # Force computation of all computed fields
        self._compute_actual_achievements()
        self._compute_theoretical_achievement()

        return {
            'object': self,
            'target_ref': self.name,
            'salesperson': self.salesperson_id.name,
            'responsible': self.responsible_id.name,
            'start_date': self.start_date.strftime('%m/%d/%Y') if self.start_date else '',
            'end_date': self.end_date.strftime('%m/%d/%Y') if self.end_date else '',
            'target_type': dict(self._fields['target_type'].selection)[self.target_type],
            'target_amount': f'{self.target_amount:,.2f}',
            'actual_achievement': f'{self.actual_achievement:,.2f}',
            'difference': f'{self.theoretical_vs_actual_amount:,.2f}',
            'achievement_percentage': f'{self.achievement_percentage:.1f}',
            'theoretical_achievement': f'{self.theoretical_achievement:,.2f}',
            'theoretical_percentage': f'{self.theoretical_achievement_percentage:.1f}',
            'company_name': self.company_id.name or 'OMAX Informatics'
        }
    

    order_ids = fields.One2many(
        'sale.order',
        'sales_target_id',
        string="Sales Orders"
    )

    sale_total = fields.Float(
        string="Total Sales",
        compute="_compute_sale_total",
        readonly=True
    )

    @api.depends('order_ids.amount_total')
    def _compute_sale_total(self):
        for rec in self:
            rec.sale_total = sum(rec.order_ids.mapped('amount_total'))



    @api.model
    def create(self, vals):
        # Check for duplicate targets
        if vals.get('salesperson_id') and vals.get('start_date') and vals.get('end_date') and vals.get('target_type'):
            existing = self.search([
                ('salesperson_id', '=', vals['salesperson_id']),
                ('target_type', '=', vals['target_type']),
                ('start_date', '<=', vals['end_date']),
                ('end_date', '>=', vals['start_date']),
                ('state', 'in', ['draft', 'open'])
            ])
            if existing:
                raise UserError(_('A target of the same type already exists for this salesperson in the specified period.'))
        
        # Validate target amount
        if vals.get('target_amount', 0) <= 0:
            raise UserError(_('Target amount must be greater than 0.'))
        
        return super(SalesTarget, self).create(vals)
    
    def write(self, vals):
        # Check for duplicate targets when updating
        if any(field in vals for field in ['salesperson_id', 'start_date', 'end_date', 'target_type']):
            for record in self:
                salesperson_id = vals.get('salesperson_id', record.salesperson_id.id)
                start_date = vals.get('start_date', record.start_date)
                end_date = vals.get('end_date', record.end_date)
                target_type = vals.get('target_type', record.target_type)
                
                existing = self.search([
                    ('id', '!=', record.id),
                    ('salesperson_id', '=', salesperson_id),
                    ('target_type', '=', target_type),
                    ('start_date', '<=', end_date),
                    ('end_date', '>=', start_date),
                    ('state', 'in', ['draft', 'open'])
                ])
                if existing:
                    raise UserError(_('A target of the same type already exists for this salesperson in the specified period.'))
        
        # Validate target amount
        if 'target_amount' in vals and vals['target_amount'] <= 0:
            raise UserError(_('Target amount must be greater than 0.'))
        
        return super(SalesTarget, self).write(vals)
    
    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date and record.end_date and record.start_date >= record.end_date:
                raise UserError(_('End date must be after start date.'))
    
    @api.constrains('state', 'end_date')
    def _check_close_date(self):
        for record in self:
            if record.state == 'closed' and record.end_date and record.end_date > fields.Date.today():
                raise UserError(_('You can only close a target after its end date.'))
    
    # Auto-tracking methods
    def _update_target_from_sale_order(self, sale_order):
        """Update target when sale order is confirmed"""
        targets = self.search([
            ('salesperson_id', '=', sale_order.user_id.id),
            ('target_type', '=', 'sale_order_confirm'),
            ('start_date', '<=', sale_order.date_order.date()),
            ('end_date', '>=', sale_order.date_order.date()),
            ('state', '=', 'open')
        ])
        
        for target in targets:
            target._compute_actual_achievements()
    
    def _update_target_from_invoice(self, invoice):
        """Update target when invoice is validated or paid"""
        # Find the salesperson from the invoice's sale order
        salesperson = None
        if invoice.invoice_origin:
            sale_order = self.env['sale.order'].search([('name', '=', invoice.invoice_origin)], limit=1)
            if sale_order:
                salesperson = sale_order.user_id

        if not salesperson:
            return

        # Update targets based on invoice state
        if invoice.state == 'posted':  # Invoice validated
            targets = self.search([
                ('salesperson_id', '=', salesperson.id),
                ('target_type', '=', 'invoice_validate'),
                ('start_date', '<=', invoice.invoice_date),
                ('end_date', '>=', invoice.invoice_date),
                ('state', '=', 'open')
            ])

            for target in targets:
                target._compute_actual_achievements()

        if invoice.payment_state == 'paid':  # Invoice paid
            targets = self.search([
                ('salesperson_id', '=', salesperson.id),
                ('target_type', '=', 'invoice_paid'),
                ('start_date', '<=', invoice.invoice_date),
                ('end_date', '>=', invoice.invoice_date),
                ('state', '=', 'open')
            ])

            for target in targets:
                target._compute_actual_achievements()