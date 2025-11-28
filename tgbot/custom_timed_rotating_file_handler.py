import bz2
import gzip
import lzma
import os
import platform
import tarfile
import zipfile

from cffi import FFI
from logging.handlers import TimedRotatingFileHandler
from time import time
from typing import Any


ffi: FFI | None = None
libc: Any = None

if platform.system() == "Linux":
    # HACK: Python believes that Linux does not store information about
    # the date of creating a file, although Glibc has such functionality.
    # And also if in the terminal call the `stat FILE` command,
    # then you can see the date
    # of creating the file

    ffi = FFI()

    # <sys/stat.h>
    ffi.cdef(
        """
struct statx {
    uint32_t stx_mask;
    uint32_t stx_blksize;
    uint64_t stx_attributes;
    uint32_t stx_nlink;
    uint32_t stx_uid;
    uint32_t stx_gid;
    uint16_t stx_mode;
    uint16_t stx_padding;
    uint64_t stx_ino;
    uint64_t stx_size;
    uint64_t stx_blocks;
    uint64_t stx_attributes_mask;
    struct {
        int64_t tv_sec;
        uint32_t tv_nsec;
        int32_t __reserved;
    } stx_atime, stx_btime, stx_ctime, stx_mtime;
    uint64_t stx_rdev_major;
    uint64_t stx_rdev_minor;
    uint64_t stx_dev_major;
    uint64_t stx_dev_minor;
    uint64_t __reserved[14];
};

int statx(int dirfd, const char *pathname, int flags, unsigned int mask, struct statx *statxbuf);
    """
    )

    libc = ffi.dlopen("libc.so.6")


class CustomTimedRotatingFileHandler(TimedRotatingFileHandler):
    """Расширенный обработчик логов с поддержкой различных форматов сжатия."""

    def __init__(
        self,
        filename,
        when="h",
        interval=1,
        backupCount=0,
        compression="zip",
        **kwargs,
    ):
        self.compression = compression.strip("'")
        super().__init__(filename, when, interval, backupCount, **kwargs)
        self.rolloverAt = self._compute_rollover_from_file_time()

    def rotate(self, source, dest):
        if os.path.exists(source):
            # Создаем резервную копию
            if self.compression == "gzip":
                with open(source, "rb") as f_in:
                    with gzip.open(f"{dest}.gz", "wb") as f_out:
                        f_out.writelines(f_in)
            elif self.compression == "bz2":
                with open(source, "rb") as f_in:
                    with bz2.open(f"{dest}.bz2", "wb") as f_out:
                        f_out.writelines(f_in)
            elif self.compression == "xz":
                with open(source, "rb") as f_in:
                    with lzma.open(f"{dest}.xz", "wb") as f_out:
                        f_out.writelines(f_in)
            elif self.compression == "zip":
                with zipfile.ZipFile(
                    f"{dest}.zip", "w", zipfile.ZIP_DEFLATED
                ) as f_out:
                    f_out.write(source, os.path.basename(source))
            elif self.compression == "tar":
                with tarfile.open(f"{dest}.tar", "w") as tar:
                    tar.add(source, arcname=os.path.basename(source))
            elif self.compression == "tar.bz2":
                with tarfile.open(f"{dest}.tar.bz2", "w:bz2") as tar:
                    tar.add(source, arcname=os.path.basename(source))
            elif self.compression == "tar.gz":
                with tarfile.open(f"{dest}.tar.gz", "w:gz") as tar:
                    tar.add(source, arcname=os.path.basename(source))
            elif self.compression == "tar.xz":
                with tarfile.open(f"{dest}.tar.xz", "w:xz") as tar:
                    tar.add(source, arcname=os.path.basename(source))
            else:
                # Если формат не распознан, просто переименовываем файл
                os.rename(source, dest)

            # Удаляем исходный файл
            if os.path.exists(source):
                os.unlink(source)

    @staticmethod
    def __get_creation_time(filename: str) -> float | None | Any:
        """
        Возвращает время создания файла в секундах с начала эпохи (Unix time).
        """

        if platform.system() == "Windows":
            return os.path.getctime(filename)
        elif platform.system() == "Linux":
            buf = ffi.new("struct statx *")

            result = libc.statx(
                -100,  # AT_FDCWD
                filename.encode("utf-8"),
                0,  # флаги
                0x00000800,  # STATX_BTIME флаг
                buf,
            )
            if result == -1:
                raise OSError("Failed to get file creation time")
            return buf.stx_btime.tv_sec

    def _compute_rollover_from_file_time(self):
        """
        Вычисляет время следующей ротации на основе времени создания файла,
        а не времени запуска обработчика.
        """
        if os.path.exists(self.baseFilename):
            # Получаем время создания файла

            file_ctime = self.__get_creation_time(self.baseFilename)

            current_time = time()

            # Рассчитываем время следующей ротации от времени создания файла
            match self.when:
                case "S":
                    interval = 1
                case "M":
                    interval = 60
                case "H":
                    interval = 60 * 60
                case "D" | "MIDNIGHT":
                    interval = 60 * 60 * 24
                case _:
                    # Для месячной и годовой ротации используем базовую реализацию
                    return super().computeRollover(int(current_time))

            next_rollover = file_ctime + (self.interval * interval)

            from datetime import datetime

            print(f"File creation time: {datetime.fromtimestamp(file_ctime)}")

            return int(next_rollover)
        else:
            # Если файл не существует, используем станда
            return super().computeRollover(int(time()))
