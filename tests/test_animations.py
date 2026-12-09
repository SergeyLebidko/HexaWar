"""Тесты анимаций: рост гексов и переход маркеров.

Запуск:

    python -m unittest tests.test_animations -v

Главное, что здесь проверяется — отсутствие моргания. В прежних попытках
анимируемую клетку карта переставала рисовать, а слой анимаций её ещё не
рисовал: на кадре завершения в клетке оставался фон. Теперь источник
отрисовки один, и проверки следят, чтобы он не раздвоился снова.
"""
import os
import sys
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame as pg  # noqa: E402

from hexawar.view import animations as anim  # noqa: E402


def setup():
    pg.init()
    pg.display.set_mode((10, 10))


class HexAnimationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup()

    def test_appear_grows(self):
        """Появление: масштаб растёт от маленького к полному."""
        now = pg.time.get_ticks()
        animation = anim.HexAnimation((0, 0), 1, True, now)
        self.assertAlmostEqual(animation.scale(now), anim.HEX_MIN_SCALE)
        middle = animation.scale(now + anim.HEX_APPEAR_MS // 2)
        self.assertGreater(middle, anim.HEX_MIN_SCALE)
        self.assertLess(middle, 1.0)
        self.assertAlmostEqual(animation.scale(now + anim.HEX_APPEAR_MS), 1.0)

    def test_vanish_shrinks(self):
        """Исчезновение: масштаб убывает до маленького."""
        now = pg.time.get_ticks()
        animation = anim.HexAnimation((0, 0), 1, False, now)
        self.assertAlmostEqual(animation.scale(now), 1.0)
        self.assertAlmostEqual(animation.scale(now + anim.HEX_VANISH_MS),
                               anim.HEX_MIN_SCALE)

    def test_finished_only_after_duration(self):
        now = pg.time.get_ticks()
        animation = anim.HexAnimation((0, 0), 1, True, now)
        self.assertFalse(animation.finished(now + anim.HEX_APPEAR_MS - 1))
        self.assertTrue(animation.finished(now + anim.HEX_APPEAR_MS))


class MarkerTransitionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup()

    def test_progress_never_negative(self):
        """До начала перехода доля равна нулю, а не отрицательна.

        Маркеры могут ждать окончания анимации гекса: их старт в будущем.
        Отрицательная доля давала отрицательную прозрачность, и отрисовка
        падала с ошибкой цвета.
        """
        marker = anim.MarkerAnimation((0, 0), 1, 2, 0)
        marker.start = 500
        self.assertEqual(marker.progress(100), 0.0)

    def test_progress_clamped_to_one(self):
        marker = anim.MarkerAnimation((0, 0), 1, 2, 0)
        self.assertEqual(marker.progress(10_000), 1.0)

    def test_dot_matching_adds_one_point(self):
        """При росте силы одна точка расходится, ещё одна появляется."""
        from hexawar.view.sprites import _dot_positions, _match_dots

        for count in range(1, 5):
            before = _dot_positions(count, 10.0, 4)
            after = _dot_positions(count + 1, 10.0, 4)
            pairs = _match_dots(before, after)
            moving = [p for p in pairs if p[0] is not None and p[1] is not None]
            appearing = [p for p in pairs if p[0] is None]
            self.assertEqual(len(appearing), 1,
                             'при %d -> %d должна появиться одна точка'
                             % (count, count + 1))
            self.assertEqual(len(moving), count,
                             'все прежние точки должны переехать')

    def test_dot_matching_removes_one_point(self):
        """При убывании силы одна точка гаснет."""
        from hexawar.view.sprites import _dot_positions, _match_dots

        before = _dot_positions(3, 10.0, 4)
        after = _dot_positions(2, 10.0, 4)
        pairs = _match_dots(before, after)
        vanishing = [p for p in pairs if p[1] is None]
        self.assertEqual(len(vanishing), 1)


class AnimatorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup()

    def test_hex_state_reports_scale(self):
        animator = anim.Animator()
        self.assertIsNone(animator.hex_state((0, 0)))
        animator.appear_hex((0, 0), 1)
        owner, scale = animator.hex_state((0, 0))
        self.assertEqual(owner, 1)
        self.assertLess(scale, 1.0)
        animator.clear()

    def test_markers_wait_for_hex_animation(self):
        """Маркеры клетки не начинаются, пока идёт анимация гекса.

        Иначе звезда проступала бы сквозь ещё не исчезнувший гекс.
        """
        animator = anim.Animator()
        animator.vanish_hex((3, 3), 1)
        animator.set_markers((3, 3), -2, -3)
        state = animator.marker_state((3, 3))
        self.assertIsNotNone(state)
        self.assertEqual(state[2], 0.0, 'переход не должен начинаться сразу')
        animator.clear()

    def test_markers_start_immediately_without_hex_animation(self):
        """Без анимации гекса маркеры начинаются сразу."""
        animator = anim.Animator()
        animator.set_markers((1, 1), 1, 2)
        state = animator.marker_state((1, 1))
        self.assertIsNotNone(state)
        self.assertGreaterEqual(state[2], 0.0)
        animator.clear()

    def test_same_markers_do_not_start(self):
        """Если влияние не изменилось, анимации нет."""
        animator = anim.Animator()
        animator.set_markers((2, 2), 3, 3)
        self.assertIsNone(animator.marker_state((2, 2)))

    def test_advance_returns_touched_cells(self):
        """Завершённые анимации возвращают свои клетки для перерисовки.

        Без этого на клетке остался бы недорисованный промежуточный спрайт.
        """
        animator = anim.Animator()
        animator.appear_hex((0, 0), 1)
        animation = animator.hexes[(0, 0)]
        animation.start -= anim.HEX_APPEAR_MS + 10
        touched = animator.advance()
        self.assertIn((0, 0), touched)
        self.assertFalse(animator.hexes)


class SameLookTest(unittest.TestCase):
    """Анимация только там, где меняется нарисованное."""

    @classmethod
    def setUpClass(cls):
        setup()

    def test_star_stays_star_without_animation(self):
        """Усиление влияния у звезды не запускает анимацию.

        Звезда рисуется по порогу, а не по числу очков: 3 и 4 выглядят
        одинаково. Без этой проверки звезда гасла и проступала заново при
        каждом ходе рядом, и это читалось как моргание.
        """
        animator = anim.Animator()
        for before, after in ((3, 4), (4, 3), (6, 3)):
            animator.set_markers((0, 0), before, after)
            self.assertIsNone(
                animator.marker_state((0, 0)),
                'звезда %+d -> %+d не должна перерисовываться'
                % (before, after))

    def test_star_appearance_and_removal_animate(self):
        """Появление и исчезновение звезды анимируются."""
        animator = anim.Animator()
        animator.set_markers((0, 0), 2, 3)
        self.assertIsNotNone(animator.marker_state((0, 0)))
        animator.clear()
        animator.set_markers((0, 0), 3, 2)
        self.assertIsNotNone(animator.marker_state((0, 0)))

    def test_star_side_change_animates(self):
        """Смена стороны звезды — другой цвет, нужна анимация."""
        animator = anim.Animator()
        animator.set_markers((0, 0), 3, -3)
        self.assertIsNotNone(animator.marker_state((0, 0)))

    def test_same_dot_count_without_animation(self):
        """То же число точек — перерисовывать нечего."""
        animator = anim.Animator()
        animator.set_markers((0, 0), 2, 2)
        self.assertIsNone(animator.marker_state((0, 0)))
        animator.set_markers((0, 0), 6, 7)   # больше шести точек не рисуется
        self.assertIsNone(animator.marker_state((0, 0)))

    def test_dot_count_change_animates(self):
        """Изменение числа точек анимируется."""
        for before, after in ((1, 2), (2, 1), (0, 1), (1, 0)):
            animator = anim.Animator()
            animator.set_markers((0, 0), before, after)
            self.assertIsNotNone(
                animator.marker_state((0, 0)),
                '%+d -> %+d должно анимироваться' % (before, after))


class NoFlickerTest(unittest.TestCase):
    """Главная защита от вчерашнего моргания."""

    @classmethod
    def setUpClass(cls):
        setup()

    def test_map_always_draws_animated_tile(self):
        """Клетку рисует карта и только она.

        Раньше карта пропускала анимируемую клетку, а её рисовал отдельный
        слой. На кадре завершения не рисовал никто — клетка мигала фоном.
        Теперь у клетки один источник отрисовки: карта спрашивает у
        аниматора параметры, но рисует сама.
        """
        from hexawar.view.mapview import MapView

        # У карты не должно быть метода, который прячет клетки: именно он
        # и создавал дырку.
        self.assertFalse(hasattr(MapView, 'set_animated'),
                         'карта снова умеет прятать клетки')
        self.assertFalse(hasattr(MapView, 'set_hidden_markers'),
                         'карта снова умеет прятать маркеры')

    def test_animator_does_not_draw(self):
        """Аниматор не рисует сам — только отдаёт состояние.

        Если бы он рисовал, источников отрисовки снова стало бы два.
        """
        animator = anim.Animator()
        animator.appear_hex((0, 0), 1)
        self.assertFalse(hasattr(animator, 'redraw'),
                         'аниматор не должен рисовать клетки')
        self.assertFalse(hasattr(animator, 'surface'))
        animator.clear()


if __name__ == '__main__':
    unittest.main()
