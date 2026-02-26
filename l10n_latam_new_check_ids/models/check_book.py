from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AccountCheckBook(models.Model):
    _name = "account.check.book"
    _description = "Check Book"
    _order = "id desc"

    name = fields.Char(required=True, default="New Check Book")
    journal_id = fields.Many2one(
        "account.journal",
        string="Bank Journal",
        required=True,
        domain="[(\"type\", \"=\", \"bank\")]",
    )
    start_number = fields.Integer(required=True)
    digit = fields.Integer(string="Digit", required=True, default=8)
    last_number = fields.Integer(required=True)
    current_number = fields.Char(compute="_compute_current_number", store=True)
    line_ids = fields.One2many("account.check.book.line", "book_id", string="Checks")

    @api.depends("line_ids.state", "line_ids.check_number", "line_ids.sequence_number")
    def _compute_current_number(self):
        for book in self:
            available_line = book.line_ids.filtered(lambda line: line.state == "new")[:1]
            book.current_number = available_line.check_number if available_line else False

    @api.constrains("start_number", "last_number", "digit")
    def _check_limits(self):
        for book in self:
            if book.start_number <= 0:
                raise ValidationError("Start number must be greater than zero.")
            if book.last_number < book.start_number:
                raise ValidationError("Last number must be greater than or equal to start number.")
            if book.digit <= 0:
                raise ValidationError("Digit must be greater than zero.")

    @api.onchange("start_number", "last_number", "digit")
    def _onchange_generate_lines(self):
        for book in self:
            if not book.start_number or not book.last_number or book.last_number < book.start_number:
                book.line_ids = [(5, 0, 0)]
                continue
            line_commands = [(5, 0, 0)]
            for number in range(book.start_number, book.last_number + 1):
                line_commands.append(
                    (
                        0,
                        0,
                        {
                            "sequence_number": number,
                            "check_number": str(number).zfill(book.digit),
                        },
                    )
                )
            book.line_ids = line_commands

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._regenerate_lines()
        return records

    def write(self, vals):
        result = super().write(vals)
        if {"start_number", "last_number", "digit"} & set(vals):
            self._regenerate_lines()
        return result

    def _regenerate_lines(self):
        for book in self:
            if not book.start_number or not book.last_number or book.last_number < book.start_number:
                book.line_ids.unlink()
                continue
            numbers = range(book.start_number, book.last_number + 1)
            book.line_ids.unlink()
            lines = [
                {
                    "book_id": book.id,
                    "sequence_number": number,
                    "check_number": str(number).zfill(book.digit),
                }
                for number in numbers
            ]
            self.env["account.check.book.line"].create(lines)


class AccountCheckBookLine(models.Model):
    _name = "account.check.book.line"
    _description = "Check Book Line"
    _order = "sequence_number"

    book_id = fields.Many2one("account.check.book", required=True, ondelete="cascade")
    sequence_number = fields.Integer(required=True)
    check_number = fields.Char(required=True)
    state = fields.Selection(
        [
            ("new", "New"),
            ("used", "Used"),
            ("cancelled", "Cancelled"),
        ],
        default="new",
        required=True,
    )

    _sql_constraints = [
        (
            "book_sequence_uniq",
            "unique(book_id, sequence_number)",
            "Each sequence number must be unique per check book.",
        ),
        (
            "book_check_number_uniq",
            "unique(book_id, check_number)",
            "Each check number must be unique per check book.",
        ),
    ]
