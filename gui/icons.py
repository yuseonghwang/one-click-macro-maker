"""QPainter로 그리는 벡터 아이콘(외부 이미지 파일 없이 선명하게 표시)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def _new_pixmap(size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    return pm


def _pen(color: QColor, width: float) -> QPen:
    pen = QPen(color)
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def make_pixmap(kind: str, color: str = "#e9ecf1", size: int = 18) -> QPixmap:
    pm = _new_pixmap(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    c = QColor(color)
    s = float(size)
    w = max(1.6, s * 0.11)

    def r(x: float, y: float, ww: float, hh: float) -> QRectF:
        return QRectF(x * s, y * s, ww * s, hh * s)

    def pt(x: float, y: float) -> QPointF:
        return QPointF(x * s, y * s)

    if kind == "record":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawEllipse(r(0.24, 0.24, 0.52, 0.52))
    elif kind == "stop":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawRoundedRect(r(0.24, 0.24, 0.52, 0.52), s * 0.08, s * 0.08)
    elif kind == "play":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawPolygon(QPolygonF([pt(0.3, 0.2), pt(0.82, 0.5), pt(0.3, 0.8)]))
    elif kind == "pause":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawRoundedRect(r(0.26, 0.22, 0.17, 0.56), s * 0.04, s * 0.04)
        p.drawRoundedRect(r(0.57, 0.22, 0.17, 0.56), s * 0.04, s * 0.04)
    elif kind == "emergency":
        poly = []
        cx = cy = s * 0.5
        rad = s * 0.4
        for i in range(8):
            ang = math.pi / 8 + i * math.pi / 4
            poly.append(QPointF(cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawPolygon(QPolygonF(poly))
        p.setPen(QPen(QColor("#ffffff")))
        f = QFont()
        f.setBold(True)
        f.setPixelSize(int(s * 0.56))
        p.setFont(f)
        p.drawText(r(0, 0, 1, 0.96), Qt.AlignmentFlag.AlignCenter, "!")
    elif kind == "privacy":
        path = QPainterPath()
        path.moveTo(pt(0.5, 0.1))
        path.lineTo(pt(0.84, 0.22))
        path.lineTo(pt(0.84, 0.5))
        path.quadTo(pt(0.8, 0.78), pt(0.5, 0.9))
        path.quadTo(pt(0.2, 0.78), pt(0.16, 0.5))
        path.lineTo(pt(0.16, 0.22))
        path.closeSubpath()
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.drawPolyline(QPolygonF([pt(0.34, 0.5), pt(0.46, 0.62), pt(0.67, 0.38)]))
    elif kind == "plus":
        p.setPen(_pen(c, w * 1.2))
        p.drawLine(pt(0.5, 0.2), pt(0.5, 0.8))
        p.drawLine(pt(0.2, 0.5), pt(0.8, 0.5))
    elif kind == "minus":
        p.setPen(_pen(c, w * 1.2))
        p.drawLine(pt(0.2, 0.5), pt(0.8, 0.5))
    elif kind == "trash":
        p.setPen(_pen(c, w))
        p.drawLine(pt(0.2, 0.28), pt(0.8, 0.28))
        p.drawLine(pt(0.4, 0.28), pt(0.42, 0.18))
        p.drawLine(pt(0.42, 0.18), pt(0.58, 0.18))
        p.drawLine(pt(0.58, 0.18), pt(0.6, 0.28))
        p.drawRoundedRect(r(0.28, 0.3, 0.44, 0.52), s * 0.05, s * 0.05)
        p.drawLine(pt(0.43, 0.42), pt(0.43, 0.7))
        p.drawLine(pt(0.57, 0.42), pt(0.57, 0.7))
    elif kind == "copy":
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r(0.3, 0.3, 0.5, 0.5), s * 0.06, s * 0.06)
        p.drawPolyline(QPolygonF([pt(0.3, 0.2), pt(0.68, 0.2), pt(0.68, 0.3)]))
        p.drawLine(pt(0.2, 0.3), pt(0.2, 0.8))
        p.drawLine(pt(0.2, 0.8), pt(0.7, 0.8))
    elif kind == "up":
        p.setPen(_pen(c, w * 1.2))
        p.drawPolyline(QPolygonF([pt(0.25, 0.6), pt(0.5, 0.32), pt(0.75, 0.6)]))
    elif kind == "down":
        p.setPen(_pen(c, w * 1.2))
        p.drawPolyline(QPolygonF([pt(0.25, 0.4), pt(0.5, 0.68), pt(0.75, 0.4)]))
    elif kind == "edit":
        p.setPen(_pen(c, w))
        p.drawLine(pt(0.22, 0.78), pt(0.72, 0.28))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawPolygon(QPolygonF([pt(0.72, 0.28), pt(0.82, 0.2), pt(0.78, 0.4)]))
        p.drawPolygon(QPolygonF([pt(0.22, 0.78), pt(0.16, 0.86), pt(0.3, 0.82)]))
    elif kind == "library":
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for (x, y) in ((0.16, 0.16), (0.54, 0.16), (0.16, 0.54), (0.54, 0.54)):
            p.drawRoundedRect(r(x, y, 0.3, 0.3), s * 0.05, s * 0.05)
    elif kind == "preview":
        path = QPainterPath()
        path.moveTo(pt(0.1, 0.5))
        path.quadTo(pt(0.5, 0.12), pt(0.9, 0.5))
        path.quadTo(pt(0.5, 0.88), pt(0.1, 0.5))
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawEllipse(r(0.38, 0.38, 0.24, 0.24))
    elif kind == "settings":
        p.setPen(_pen(c, w * 0.9))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(r(0.28, 0.28, 0.44, 0.44))
        for i in range(8):
            ang = i * math.pi / 4
            p.drawLine(
                QPointF(s * 0.5 + s * 0.27 * math.cos(ang), s * 0.5 + s * 0.27 * math.sin(ang)),
                QPointF(s * 0.5 + s * 0.4 * math.cos(ang), s * 0.5 + s * 0.4 * math.sin(ang)),
            )
    elif kind == "theme":
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(r(0.16, 0.16, 0.68, 0.68))
        path = QPainterPath()
        path.moveTo(pt(0.5, 0.16))
        path.arcTo(r(0.16, 0.16, 0.68, 0.68), 90, -180)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawPath(path)
    elif kind == "help":
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(r(0.12, 0.12, 0.76, 0.76))
        f = QFont()
        f.setBold(True)
        f.setPixelSize(int(s * 0.52))
        p.setFont(f)
        p.setPen(QPen(c))
        p.drawText(r(0, -0.02, 1, 1), Qt.AlignmentFlag.AlignCenter, "?")
    elif kind == "save":
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(pt(0.16, 0.16))
        path.lineTo(pt(0.68, 0.16))
        path.lineTo(pt(0.84, 0.32))
        path.lineTo(pt(0.84, 0.84))
        path.lineTo(pt(0.16, 0.84))
        path.closeSubpath()
        p.drawPath(path)
        p.drawRect(r(0.32, 0.16, 0.3, 0.22))
        p.drawRect(r(0.3, 0.54, 0.4, 0.3))
    elif kind == "folder":
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QPolygonF([pt(0.12, 0.3), pt(0.12, 0.82), pt(0.88, 0.82), pt(0.88, 0.34), pt(0.48, 0.34), pt(0.4, 0.2), pt(0.12, 0.2), pt(0.12, 0.3)]))
    elif kind == "new":
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QPolygonF([pt(0.24, 0.1), pt(0.6, 0.1), pt(0.78, 0.28), pt(0.78, 0.9), pt(0.24, 0.9), pt(0.24, 0.1)]))
        p.drawLine(pt(0.6, 0.1), pt(0.6, 0.28))
        p.drawLine(pt(0.6, 0.28), pt(0.78, 0.28))
    elif kind == "open":
        p.setPen(_pen(c, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QPolygonF([pt(0.1, 0.28), pt(0.44, 0.28), pt(0.52, 0.4), pt(0.88, 0.4), pt(0.88, 0.82), pt(0.1, 0.82), pt(0.1, 0.28)]))
    elif kind == "check":
        p.setPen(_pen(c, w * 1.3))
        p.drawPolyline(QPolygonF([pt(0.2, 0.52), pt(0.42, 0.74), pt(0.8, 0.28)]))
    else:
        p.setPen(_pen(c, w))
        p.drawEllipse(r(0.2, 0.2, 0.6, 0.6))
    p.end()
    return pm


def make_icon(kind: str, color: str = "#e9ecf1", size: int = 18) -> QIcon:
    icon = QIcon()
    icon.addPixmap(make_pixmap(kind, color, size))
    icon.addPixmap(make_pixmap(kind, color, size * 2))
    return icon


def app_icon(size: int = 64) -> QIcon:
    """프로그램 아이콘: 둥근 사각형 위에 마우스 포인터 + 클릭 표시."""
    icon = QIcon()
    for s in (size, 32, 16):
        pm = _new_pixmap(s)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg = QColor("#2563eb")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92), s * 0.2, s * 0.2)
        # 마우스 포인터
        p.setBrush(QBrush(QColor("#ffffff")))
        p.drawPolygon(QPolygonF([
            QPointF(s * 0.3, s * 0.2), QPointF(s * 0.3, s * 0.76),
            QPointF(s * 0.44, s * 0.62), QPointF(s * 0.55, s * 0.86),
            QPointF(s * 0.64, s * 0.82), QPointF(s * 0.53, s * 0.58),
            QPointF(s * 0.7, s * 0.55),
        ]))
        # 클릭 파장
        p.setPen(QPen(QColor("#ffd166"), max(1.5, s * 0.06)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(s * 0.28, s * 0.16, s * 0.5, s * 0.5), 30 * 16, 80 * 16)
        p.end()
        icon.addPixmap(pm)
    return icon
